# SPDX-License-Identifier: LGPL-2.1-or-later
"""The tools of the board editor (electronics_pcb_ui.BoardEditor): what the pointer does on a board. Each changes the design
only through editor.edit(name, function of the Design), which is one undo step and refuses in words.

    Draft            things that are being moved: a design of their own over the real one, so that airwires and the live
                     check see them where they are; commit() puts them into the design, drop() leaves everything as it was
    MoveTool         parts and anything else, picked up and put down; PlaceTool: a new part from the library
    RouteTool        a trace by hand (ecad/route.Router), ViaTool, RipupTool
    ShapeTool        corners one after the other (a pour, a keep-out, an outline, a drawing); BoxTool, RoundTool, SlotTool
    TextTool, HoleTool, MeasureTool

options(): the rows a tool shows in the Inspector while it runs (electronics_pcb_panels.Row)."""

import copy
import math

from . import electronics_draw as draw
from .compat import QtCore, QtGui
from .ecad import board_ops, model, place
from .ecad import route as routing
from .ecad.model import Fact
from .electronics_canvas import ALT, CTRL, SHIFT, Tool, length_text, read_length
from .electronics_pcb_draw import _shape_prims, title
from .i18n import tjoin, tr, trn

MM = 1_000_000


HEAVY = 150  # things


class Draft:
    """`uids` as copies in a board that shares everything else with the real one. The editor's shapes, airwires and live
    check look at it until commit() or drop()."""

    def __init__(self, editor, uids, things=()):
        self.editor = editor
        real = editor.design
        self.design = design = copy.copy(real)
        design.board = board = copy.copy(real.board)
        uids = set(uids)

        def those(group, deep=True):
            return [(one.copy() if deep else copy.copy(one)) if one.uid in uids or not deep else one for one in group]

        board.footprints = those(board.footprints)
        board.tracks, board.vias = those(board.tracks, False), those(board.vias, False)  # (their ends follow parts)
        board.zones, board.graphics = those(board.zones), those(board.graphics)
        board.nets, board.groups = list(board.nets), list(board.groups)
        for one in things:  # new ones
            {model.BoardFootprint: board.footprints, model.Track: board.tracks, model.Via: board.vias,
             model.Zone: board.zones}.get(type(one), board.graphics).append(one)
        self.uids = set(uids) | {one.uid for one in things}
        self.new = {one.uid for one in things}
        self.start = {one.uid for one in board.tracks}
        self.follow = board_ops.followers(design, uids) if uids else []  # (these ends of traces come along the whole way)
        self.touched = set(self.uids) | {uid for uid, _end in self.follow}
        editor.look_at(design)
        if things:
            editor.live.update(self.new)

    def apply(self, change):
        """change(design) -> uids; the airwires follow."""
        self.touched |= set(change(self.design))
        self.touched |= self.start - {one.uid for one in self.design.board.tracks}
        if self.heavy:  # (the airwires follow when it rests)
            state = self.editor.live.state
            for kind, one in self.things():
                state.update(one)
        else:
            self.editor.live.update(self.touched)

    @property
    def heavy(self):
        """So much on the pointer that what hangs on it is worked out when it rests."""
        return len(self.touched) > HEAVY

    def things(self):
        return [(kind, one) for kind, one in board_ops.everything(self.design.board) if one.uid in self.touched]

    def items(self):
        """What is painted on the pointer."""
        picture = self.editor.picture
        out = []
        for kind, one in self.things():
            out += picture.items_of(kind, one)
        return out

    def commit(self, name):
        editor, made, touched = self.editor, self.design.board, self.touched
        editor.look_at(None)

        def put(design):
            board = design.board
            board_ops.drop_points(made)
            for group in ("footprints", "tracks", "vias", "zones", "graphics"):  # (what was not touched stays the same thing)
                was = {one.uid: one for one in getattr(board, group) if one.uid not in touched}
                setattr(board, group, [was.get(one.uid, one) for one in getattr(made, group)])
            board.nets = made.nets
            board_ops.stale(design)
            return touched

        return editor.edit(name, put)

    def drop(self):
        self.editor.look_at(None)
        self.editor.live.update(self.touched)


def _paint(painter, items, palette, scale, colour=None, alpha=None, picture=None):
    """Items on the pointer, layer by layer in the scene's order, only what the look shows."""
    layers = picture.scene.layers
    by = {}
    for one in items:
        by.setdefault(one.layer, []).append(one)
    for layer in layers:
        those = by.get(layer.name)
        if those and layer.visible:
            draw.paint_items(painter, those, palette, scale, colour, 0.0, alpha or max(layer.opacity, 0.5), layer.colour)


class BoardTool(Tool):
    """The base: `editor`, and what it shows in the Inspector."""

    def __init__(self, editor):
        super().__init__(editor.canvas)
        self.editor = editor

    def options(self):
        return []

    @property
    def reach(self):
        return self.canvas.reach / self.canvas.view.scale

    def length(self, nm):
        return length_text(nm, self.editor.unit)


# ------------------------------------------------------------------------------------------------- moving
class MoveTool(BoardTool):
    """Move: a click picks up, a click puts down; or a drag (`keys` and where it began). Right-click turns 90 degrees, the
    middle button turns the part over."""

    name = tr("Move")
    hint = tr("Click what to move")
    keys = ("Left", "Right", "Up", "Down")

    def __init__(self, editor, keys=(), at=None, drag=False, label=tr("Move")):
        super().__init__(editor)
        self.draft, self.drag, self.label = None, drag, label
        self.wanted, self.at = list(keys), at
        self.moved = False
        self.offset, self.last = (0, 0), None
        self._drawn = None
        self.field = None

    def start(self):
        if self.wanted and not self.drag:
            at = self.at or self.canvas.at
            uids = self.editor.uids_of(self.wanted)
            if at is None or (self.canvas.width() < 90):
                at = board_ops.centre(self.editor.design, uids) if uids else None
            if at is not None:
                self._take(self.wanted, *at)

    def _take(self, keys, x, y, things=()):
        editor = self.editor
        fields = [key for key in keys if isinstance(key, tuple) and key[0] == "field"]
        uids = editor.uids_of(keys) if not (fields and len(keys) == len(fields)) else []
        design = editor.design
        if fields and not uids:
            self.field = fields[0]
            uids = [self.field[1]]
        else:
            self.field = None
            uids = board_ops.with_groups(design, uids)
        if not uids:
            return False
        try:
            found = board_ops.named(design, uids)
            locked = [board_ops.title(kind, one) for kind, one in found if one.locked]
            if locked and self.field is None:
                raise board_ops.BoardError(tr("{thing} is locked: unlock it to move it.", thing=locked[0]))
            board_ops._outline_free(design, found)
        except ValueError as exc:
            editor.say(str(exc))
            return False
        self.draft = Draft(editor, uids)
        self._hold(x, y, found)
        return True

    def _hold(self, x, y, found):
        """What was picked up is held at the point that goes on the grid."""
        if self.field:
            fp = found[0][1]
            one = model.find_field(fp, self.field[2])
            base = place.apply(place.footprint_matrix(fp), one.x, one.y)
        elif len(found) == 1:
            base = board_ops.place_of(*found[0])
            if found[0][0] == "track":
                track = found[0][1]
                far = math.hypot(track.x2 - x, track.y2 - y) < math.hypot(track.x1 - x, track.y1 - y)
                base = (track.x2, track.y2) if far else base
        else:
            parts = [one for kind, one in found if kind == "footprint"]
            first = min(parts, key=lambda one: math.hypot(one.x - x, one.y - y)) if parts else None
            base = (first.x, first.y) if first is not None else board_ops.place_of(*found[0])
        self.base = base
        self.offset = (base[0] - x, base[1] - y)
        self.last = base
        self.moved = False
        self._drawn = None
        self.canvas.lift(self.editor.keys_of(self.draft.touched))
        self.say(tr("Click to put it down. Right-click turns it, the middle button turns it over, Esc leaves it where it was"))
        self.editor.moving(self.draft)

    def _to(self, x, y, mods):
        """The held point goes to the grid nearest to (x, y)."""
        goal = self.snap(x + self.offset[0], y + self.offset[1], mods)
        dx, dy = goal[0] - self.last[0], goal[1] - self.last[1]
        if not dx and not dy:
            return
        if self.field:
            uid, name = self.field[1:]
            self.draft.apply(lambda design: board_ops.move_field(design, uid, name, *goal))
        else:
            mine = list(self.draft.uids)
            self.draft.apply(lambda design: board_ops.move(design, mine, dx, dy, self.draft.follow))
        self.last, self.moved, self._drawn = goal, True, None
        self.canvas.lift(self.editor.keys_of(self.draft.touched))
        self.editor.moving(self.draft)
        self.say(tr("{place}   {shift} from where it was. Right-click turns it, the middle button turns it over",
                    place=self._place(goal), shift="X %s  Y %s" % (self.length(goal[0] - self.base[0]), self.length(goal[1] - self.base[1]))))

    def _place(self, at):
        x, y = self.editor.shown_place(*at)
        return "X %s  Y %s" % (self.length(x), self.length(y))

    def press(self, x, y, mods=frozenset()):
        if self.draft is None:
            keys = self.wanted if self.drag else self.canvas.pick(x, y, self.editor.can_move)[:1]
            if not keys:
                self.editor.say(tr("There is nothing to move here."))
                return
            if not self.drag and keys[0] in self.canvas.selection:
                keys = list(self.canvas.selection)
            if not self._take(keys, x, y) and self.drag:
                self.canvas.stop(self)
        elif not self.drag:
            self._to(x, y, mods)
            self.put()

    def move(self, x, y, mods=frozenset()):
        if self.draft is not None:
            self._to(x, y, mods)
        elif not self.drag:
            self.canvas.hover(self.canvas.pick(x, y, self.editor.can_move))

    def release(self, x, y, mods=frozenset()):
        if self.drag and self.draft is not None:
            self._to(x, y, mods)
            self.put()

    def put(self):
        """It stays where it is now."""
        draft, self.draft = self.draft, None
        if draft is None:
            return
        self.editor.moving(None)
        if self.moved or draft.new:
            draft.commit(self.label)
        else:
            draft.drop()
        self.canvas.lift(())
        self._next()

    def _next(self):
        if self.drag:
            self.canvas.stop(self)
        else:
            self.wanted = []
            self.say(tr("Click what to move, Esc ends"))

    def _turn(self, degrees):
        if self.draft is None or self.field:
            return bool(self.draft)
        design, uids = self.draft.design, list(self.draft.uids)
        about = self.last if len(uids) == 1 else board_ops.centre(design, uids)
        self._do(lambda d: board_ops.turn(d, uids, degrees, about, self.draft.follow))
        return True

    def _over(self):
        if self.draft is None or self.field:
            return bool(self.draft)
        design, uids = self.draft.design, list(self.draft.uids)
        parts = [one for kind, one in board_ops.named(design, uids) if kind == "footprint"]
        if not parts:
            self.editor.say(tr("Only a part can be turned over."))
            return True
        self.draft.follow = []  # (its traces are on the other side now)
        self._do(lambda d: board_ops.flip(d, uids))
        return True

    def _do(self, change):
        try:
            self.draft.apply(change)
        except ValueError as exc:
            self.editor.say(str(exc))
            return
        self.moved, self._drawn = True, None
        found = board_ops.named(self.draft.design, list(self.draft.uids))
        if len(found) > 1:  # the held point has turned with the rest
            parts = [one for kind, one in found if kind == "footprint"]
            at = min(((one.x, one.y) for one in parts), key=lambda p: math.dist(p, self.last), default=self.last)
            self.offset = (self.offset[0] + at[0] - self.last[0], self.offset[1] + at[1] - self.last[1])
            self.last = at
        self.canvas.lift(self.editor.keys_of(self.draft.touched))
        self.editor.moving(self.draft)

    def right(self, x, y, mods=frozenset()):
        return self._turn(-90 if SHIFT in mods else 90)

    def middle(self, x, y, mods=frozenset()):
        return self._over()

    def key(self, name, mods=frozenset()):
        step = {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.get(name)
        if step is None or self.draft is None or self.field:
            return False
        grid = self.canvas.grid.step
        if self.canvas.view.flip:
            step = (-step[0], step[1])
        self.offset = (self.offset[0] + step[0] * grid, self.offset[1] + step[1] * grid)
        uids = list(self.draft.uids)
        self.last = (self.last[0] + step[0] * grid, self.last[1] + step[1] * grid)
        self._do(lambda design: board_ops.move(design, uids, step[0] * grid, step[1] * grid, self.draft.follow))
        return True

    def cancel(self):
        if self.draft is None:
            return False
        self._leave()
        if self.drag or self.wanted:
            return False  # (one thing: the tool ends with it)
        self.say(tr("Click what to move, Esc ends"))
        return True

    def _leave(self):
        draft, self.draft = self.draft, None
        if draft is not None:
            self.editor.moving(None)
            draft.drop()
            self.canvas.lift(())

    def stop(self):
        self._leave()

    def redraw(self):
        self._leave()

    def paint(self, painter, view, palette):
        if self.draft is None:
            return
        if self._drawn is None:
            self._drawn = self.draft.items()
        _paint(painter, self._drawn, palette, view.scale, picture=self.editor.picture)
        zones = [one for one in self._drawn if one.key in self.draft.uids or self.draft.new]
        painter.setPen(QtGui.QPen(palette.colour("select"), 1.4 / view.scale))
        for one in zones:
            if one.zone:
                painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in one.zone]))

    def options(self):
        return self.editor.inspector_rows(list(self.draft.uids), self.draft.design) if self.draft is not None and not self.field else []


class PlaceTool(MoveTool):
    """New things on the pointer: a click puts them down. `make()` -> [things] at (0, 0) about, anew for each one placed; once:
    only one."""

    name = tr("Place")

    def __init__(self, editor, make, label=tr("Place"), once=False, turned=0, side="front"):
        super().__init__(editor, label=label)
        self.make, self.once, self.turned, self.side = make, once, turned, side

    def start(self):
        self._new(*(self.canvas.at or (0, 0)))

    def _new(self, x, y):
        things = self.make()
        if not things:
            self.canvas.stop(self)
            return
        self.draft = Draft(self.editor, (), things)
        found = board_ops.named(self.draft.design, [one.uid for one in things])
        self._hold(x, y, found)
        self.offset = (0, 0)
        self._to(x, y, frozenset())
        self.moved = True

    def press(self, x, y, mods=frozenset()):
        if self.draft is not None:
            self._to(x, y, mods)
            self.put()

    def _next(self):
        if self.once:
            self.canvas.stop(self)
        else:
            self._new(*(self.canvas.at or (0, 0)))

    def cancel(self):
        self._leave()
        return False


# ------------------------------------------------------------------------------------------------- routing
class RouteTool(BoardTool):
    """Route Manual."""

    name = tr("Route Manual")
    hint = tr("Click a pad, a trace, a via or an airwire")
    keys = ("Space", "Backspace", "Enter", "/", "Ctrl+Up", "Ctrl+Down", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "Tab")
    SETTLE_MS = 60

    def __init__(self, editor):
        super().__init__(editor)
        self.router = None
        self.left = []  # the places of the net that the trace can still go to
        self._again = QtCore.QTimer(self.canvas)
        self._again.setSingleShot(True)
        self._again.setInterval(self.SETTLE_MS)
        self._again.timeout.connect(self.settle)

    @property
    def aside(self):
        """{uid: a trace or via that is pushed aside, None: gone}"""
        return dict(self.router.moved, **self.router.proposal.moves) if self.busy else {}

    def _lift(self):
        """What is pushed aside is not in the picture where it was."""
        aside = self.aside
        if aside or self.canvas.lifted:
            self.canvas.lift(self.editor.keys_of(aside) if aside else ())

    # -- what the person chose, kept from trace to trace
    def _new(self):
        how = self.editor.routing
        made = routing.Router(self.editor.design, how["mode"], how["corner"], self.editor.live.state, how["loops"])
        made.typed_width, made.typed_via, made.typed_drill = how["width"], how["via"], how["drill"]
        return made

    @property
    def busy(self):
        return self.router is not None and self.router.active

    def press(self, x, y, mods=frozenset()):
        editor = self.editor
        if not self.busy:
            self._begin(x, y, mods)
            return
        router = self.router
        router.move(*self._goal(x, y, mods), self.reach)
        made = router.settle()
        if len(made.points) < 2:
            return
        if SHIFT in mods:
            self._try(router.end_with_via)
            self._done(False)
            return
        if not made.legal and router.mode != "ignore":
            self._why()
            if len(made.points) < 2 or made.end == router.at:
                return
        if router.fix():
            self._done(True)
        else:
            self._say()
        editor.canvas.update()

    def _goal(self, x, y, mods):
        """A trace goes along the grid, but to the middle of what it can end on."""
        spot, item = self.router.snapped(x, y, self.reach)
        return (x, y) if item is not None else self.snap(x, y, mods)

    def _begin(self, x, y, mods):
        editor = self.editor
        self.router = router = self._new()
        layer = editor.look.active
        try:
            router.start(x, y, layer, self.reach)
            if router.begun_on is not None and not router.net and router.begun_on.kind == "pad":
                editor.say(tr("This pad has no net: the trace joins nothing on the schematic."))
        except ValueError as exc:
            wire = editor.airwire_at(x, y, self.reach)
            if wire is None:
                self.router = None
                editor.say(str(exc))
                return
            _net, a, b, _u, _v = wire
            near = a if math.dist(a, (x, y)) <= math.dist(b, (x, y)) else b
            try:
                router.start(*near, layer, self.reach)
            except ValueError as again:
                self.router = None
                editor.say(str(again))
                return
        if router.layer != layer:
            editor.set_active(router.layer)
        self.left = self._targets()
        self.canvas.hover(None)
        editor.light_net(router.net)
        self._say()
        editor.options_changed()

    def _targets(self):
        """The places of the net's other copper: where the airwire of the trace points."""
        router, wires = self.router, self.editor.live.wires
        if not router.net:
            return []
        begun = router.begun_on.uid if router.begun_on is not None else None
        out = []
        for group in wires.groups(router.net):
            pieces = [wires.pieces[key] for key in group]
            if any(one.uid == begun for one in pieces):
                continue
            out += [place_ for one in pieces if one.kind != "zone" for place_ in one.anchors()]
        return out

    def move(self, x, y, mods=frozenset()):
        if not self.busy:
            found = self.canvas.pick(x, y, lambda key: self.editor.kind_of(key) in ("footprint", "track", "via"))
            self.canvas.hover(found)
            return
        self.router.move(*self._goal(x, y, mods), self.reach, quick=True)
        self._again.start()
        self._say()

    def settle(self):
        """The pointer stands still: the exact way."""
        try:
            if self.busy:
                self.router.settle()
                self._say()
                self.update()
        except Exception as exc:
            from . import warn

            warn("electronics, routing: %s" % exc)

    def _say(self):
        self._lift()
        router = self.router
        made = router.proposal
        words = tr("{net}   {width} wide   {length} long on {layer}.", net=router.net or tr("no net"), width=self.length(router.width),
                   length=self.length(router.length), layer=title(self.editor.design.board, router.layer))
        if made.reached:
            hint = tr("Click to end it here")
        elif not made.legal or made.blocked:
            hint = router.why_not()
        else:
            hint = tr("Space: via and the other side, Backspace: a corner back, right-click: the other corner")
        self.say(tjoin("   ", [words, hint]))

    def _why(self):
        words = self.router.why_not()
        if words:
            self.editor.say(words)

    def _try(self, call, *args):
        try:
            return call(*args)
        except ValueError as exc:
            self.editor.say(str(exc))
            return None

    def _done(self, arrived):
        """What is fixed goes into the design; the tool waits for the next one."""
        router, self.router = self.router, None
        self._again.stop()
        self.canvas.lift(())
        if router is not None and router.pieces:
            words = tr("Route {net}", net=router.net) if router.net else tr("Route")

            def put(design):
                new, gone = router.commit(design)
                return list(new) + list(gone)

            self.editor.edit(words, put, ("board", "board_tracks", "board_vias", "board_zones"))
        self.left = []
        self.editor.light_net("")
        count = self.editor.open_count
        begin = [trn("{n} still to be routed.", "{n} still to be routed.", count, about="connections")] if count else [tr("Everything is routed.")] if arrived else []
        self.say(tjoin(" ", begin + [RouteTool.hint]))
        self.editor.options_changed()

    def double(self, x, y, mods=frozenset()):
        if self.busy:
            self._done(False)

    def right(self, x, y, mods=frozenset()):
        if not self.busy:
            return False
        if SHIFT in mods:
            order = routing.Router.CORNERS
            self.set_corner(order[(order.index(self.router.corner) + 1) % len(order)])
        else:
            self.router.swap()
        self._say()
        return True

    def middle(self, x, y, mods=frozenset()):
        return self.key("Space", mods)

    def key(self, name, mods=frozenset()):
        editor = self.editor
        copper = editor.design.board.copper
        if name in ("Ctrl+Up", "Ctrl+Down"):
            now = copper.index(self.router.layer if self.busy else editor.look.active)
            to = max(0, min(len(copper) - 1, now + (-1 if name == "Ctrl+Up" else 1)))
            self.change_layer(copper[to])
            return True
        if name == "Space":
            self.change_layer(None)
            return True
        if not self.busy:
            return False
        if name == "Backspace":
            if not self.router.back():
                self.cancel()
            else:
                self._layer_now()
                self._say()
            return True
        if name == "Enter":
            self.router.fix()
            self._done(False)
            return True
        if name == "/":
            self.router.swap()
            self._say()
            return True
        if name in "0123456789." or name == "Tab":
            at = self.canvas.at or self.router.at
            box = self.canvas.ask(*at, "" if name == "Tab" else name, self._typed, hint=tr("Width of the trace"))
            box.setCursorPosition(len(box.text()))
            box.deselect()
            return True
        return False

    def _typed(self, text):
        try:
            self.set_width(read_length(text, self.editor.unit) if text.strip() else 0)
        except ValueError as exc:
            return str(exc)
        return None

    def set_width(self, width):
        if self.busy:
            self.router.set_width(width)
        elif width and width < self.editor.design.rules.track:
            raise board_ops.BoardError(tr("The rules ask for traces of {width} or more.", width=self.length(self.editor.design.rules.track)))
        self.editor.routing["width"] = width
        self.editor.options_changed()
        self.canvas.update()

    def set_via(self, size, drill):
        if size and drill and drill >= size:
            raise board_ops.BoardError(tr("A via's hole is smaller than the via."))
        self.editor.routing.update(via=size, drill=drill)
        if self.busy:
            self.router.set_via(size, drill)
        self.editor.options_changed()

    def set_mode(self, mode):
        self.editor.routing["mode"] = mode
        if self.busy:
            self.router.set_mode(mode)
            self._say()
        self.canvas.update()

    def set_corner(self, corner):
        self.editor.routing["corner"] = corner
        if self.busy:
            self.router.set_corner(corner)
            self._say()
        self.canvas.update()

    def change_layer(self, layer):
        if self.busy:
            self._try(self.router.change_layer, layer)
            self._layer_now()
            self._say()
        else:
            copper = self.editor.design.board.copper
            if layer is None:
                layer = copper[(copper.index(self.editor.look.active) + 1) % len(copper)]
            self.editor.set_active(layer)
        self.canvas.update()

    def _layer_now(self):
        if self.router.layer != self.editor.look.active:
            self.editor.set_active(self.router.layer)

    def cancel(self):
        """The loose piece goes; what was clicked stays."""
        if not self.busy:
            return False
        self._done(False)
        return True

    def stop(self):
        if self.busy:
            self._done(False)
        self._again.stop()
        self.editor.light_net("")

    def redraw(self):
        if self.router is not None and not self.editor.own_change:
            self.router = None
            self.canvas.lift(())
            self.editor.light_net("")

    def paint(self, painter, view, palette):
        if not self.busy:
            return
        router, picture = self.router, self.editor.picture
        made = router.proposal
        for block in made.blocked:
            shape = block.item.shape
            painter.setPen(QtCore.Qt.NoPen)
            draw.paint_items(painter, [draw.Item(None, "x", _shape_prims(shape))], palette, view.scale, "error", 2.0, 0.7)
        items = []
        aside = [copy.copy(one) for one in self.aside.values() if one is not None]
        for one in aside:
            one.uid = ""  # (the shapes that are known by its uid are where it was)
        for kind, one in [("via" if isinstance(p, model.Via) else "track", p) for p in aside + router.pieces + made.tracks]:
            items += picture.items_of(kind, one)
        colours = {layer.name: layer.colour for layer in picture.scene.layers}
        gap = router.world.rules.net_class(router.net).clearance
        wide = [("line", [p[:2] for p in board_ops.track_points(t)], t.width + 2 * gap, None) for t in made.tracks]
        if wide:
            draw.paint_items(painter, [draw.Item(None, "x", wide)], palette, view.scale, colours.get(router.layer, router.layer), 0, 0.18)
        for layer in picture.scene.layers:
            those = [one for one in items if one.layer == layer.name]
            if those:
                draw.paint_items(painter, those, palette, view.scale, None, 0.0, None, layer.colour)
        if made.target is not None:
            draw.paint_items(painter, [draw.Item(None, "x", _shape_prims(made.target.shape))], palette, view.scale, "probe", 1.5, 0.6)
        elif self.left:
            x, y = made.end or router.at
            to = min(self.left, key=lambda p: (p[0] - x) ** 2 + (p[1] - y) ** 2)
            painter.setPen(QtGui.QPen(palette.colour("probe"), 1.2 / view.scale))
            painter.drawLine(QtCore.QLineF(x, y, *to))

    def options(self):
        from .electronics_pcb_panels import Row

        editor, how = self.editor, self.editor.routing
        rules = editor.nets
        net = self.router.net if self.busy else ""
        size, drill = rules.via(net)
        modes = [("walk", tr("Walkaround")), ("push", tr("Push", about="a new trace pushes the others aside")), ("stop", tr("Stop at Obstacle")), ("ignore", tr("Ignore Obstacle"))]
        return [
            Row(tr("Signal"), "info", net or tr("none yet")),
            Row(tr("Layer"), "choice", editor.look.active, self.change_layer, [(n, title(editor.design.board, n)) for n in editor.design.board.copper]),
            Row(tr("Width"), "length", how["width"] or rules.width(net), self.set_width, hint=tr("0: the width of the net class")),
            Row(tr("Via"), "length", how["via"] or size, lambda v: self.set_via(v, how["drill"]), hint=tr("0: the via of the net class")),
            Row(tr("Via hole"), "length", how["drill"] or drill, lambda v: self.set_via(how["via"], v)),
            Row(tr("Obstacles"), "choice", how["mode"], self.set_mode, modes),
            Row(tr("Corners", about="how a trace turns"), "choice", how["corner"], self.set_corner,
                [("45", tr("45 degrees")), ("90", tr("90 degrees")), ("free", tr("Any angle")), ("arc", tr("Rounded", about="how a corner is cut"))]),
            Row(tr("Remove loops"), "bool", how["loops"], lambda on: how.update(loops=on),
                hint=tr("An older way of the same net that the new trace makes needless goes")),
        ]


class ViaTool(BoardTool):
    name = tr("Via")
    hint = tr("Click where the via goes; its net is what it lands on")

    def __init__(self, editor):
        super().__init__(editor)
        self.at = None

    def _made(self, x, y, mods):
        editor, how = self.editor, self.editor.routing
        x, y = self.snap(x, y, mods)
        net = how.get("via_net") or board_ops.net_at(editor.design, x, y) or self._pour(x, y)
        size, drill = editor.nets.via(net)
        return x, y, net, how["via"] or size, how["drill"] or drill

    def _pour(self, x, y):
        """The net of the pour there, on the active layer first."""
        found = [one for one in self.editor.design.board.zones if one.net and one.keepout is None
                 and any(polygon and board_ops.inside(polygon[0], x, y) for polygon in one.outline)]
        found.sort(key=lambda one: (self.editor.look.active not in one.layers, -one.priority))
        return found[0].net if found else ""

    def move(self, x, y, mods=frozenset()):
        self.at = self._made(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        x, y, net, size, drill = self._made(x, y, mods)
        world = routing.World(self.editor.design, self.editor.live.state)
        own = tuple(one.uid for layer in world.copper for one in world.items.at(layer, x, y) if one.net == net)
        spot = world.via_place(x, y, size, drill, net, None, own)
        if spot is None:
            blocks = world.via_blocks(x, y, size, drill, net, None, own)
            self.editor.say(tr("There is no room for a via here: {thing} is too near.", thing=routing.Router.name_of(blocks[0].item)) if blocks
                            else tr("There is no room for a via here: something is too near."))
            return
        if self.editor.edit(tr("Via"), lambda design: board_ops.add_via(design, *spot, net, size, drill), ("board", "board_vias", "board_zones")):
            if spot != (x, y):
                self.editor.say(Fact(tr("The via was moved {distance} to keep the rules.", distance=self.length(math.dist(spot, (x, y))))))

    def paint(self, painter, view, palette):
        if self.at:
            x, y, net, size, drill = self.at
            prims = [("disc", x, y, size / 2, "via"), ("disc", x, y, drill / 2, "hole")]
            for prim in prims:
                draw.paint_items(painter, [draw.Item(None, "x", [prim])], palette, view.scale, None, 0, 0.85)

    def options(self):
        from .electronics_pcb_panels import Row

        editor, how = self.editor, self.editor.routing
        size, drill = editor.nets.via(how.get("via_net", ""))

        def put(**values):
            how.update(values)
            editor.options_changed()

        return [
            Row(tr("Signal"), "choice", how.get("via_net", ""), lambda net: put(via_net=net), [("", tr("What it lands on"))] + [(n, n) for n in editor.net_names()]),
            Row(tr("Diameter"), "length", how["via"] or size, lambda v: put(via=v), hint=tr("0: the via of the net class")),
            Row(tr("Hole"), "length", how["drill"] or drill, lambda v: put(drill=v)),
        ]


class RipupTool(BoardTool):
    name = tr("Ripup")
    hint = tr("Click a trace or a via: it goes back to an airwire. Shift: all of it from pad to pad, Ctrl: the whole net")
    cursor = QtCore.Qt.PointingHandCursor

    def __init__(self, editor, whole=""):
        super().__init__(editor)
        self.whole = whole  # "", "path", "net"

    def _found(self, x, y):
        return self.canvas.pick(x, y, lambda key: self.editor.kind_of(key) in ("track", "via"))

    def move(self, x, y, mods=frozenset()):
        self.canvas.hover(self._found(x, y))

    def press(self, x, y, mods=frozenset()):
        found = self._found(x, y)
        if not found:
            self.editor.say(tr("Click a trace or a via."))
            return
        whole = "net" if CTRL in mods else "path" if SHIFT in mods else self.whole
        self.editor.rip_up([found[0]], whole)


# ------------------------------------------------------------------------------------------------- drawing
class ShapeTool(BoardTool):
    """Corners one after the other. `done(points)` gets them; `closed`: an area, ended by a click on the first corner, a
    double click or Enter."""

    keys = ("Backspace", "Enter", "/", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", ".", "-")

    def __init__(self, editor, name, done, closed=True, layer=None, rows=None, hint="", most=0):
        super().__init__(editor)
        self.most = most  # it ends by itself with so many corners
        self.name, self.done, self.closed, self.layer, self.rows = name, done, closed, layer, rows
        self.points, self.at = [], None
        self.free = False
        self.hint = hint or tr("Click the first corner")

    def _next(self, x, y, mods):
        x, y = self.snap(x, y, mods)
        if self.points and not self.free:  # along the axes and at 45 degrees
            x0, y0 = self.points[-1]
            dx, dy = x - x0, y - y0
            if abs(dx) > 2.4 * abs(dy):
                y = y0
            elif abs(dy) > 2.4 * abs(dx):
                x = x0
            else:
                far = max(abs(dx), abs(dy))
                x, y = x0 + int(math.copysign(far, dx)), y0 + int(math.copysign(far, dy))
        return x, y

    def _closes(self, x, y):
        return self.closed and len(self.points) > 2 and self.canvas.pixels(x - self.points[0][0], y - self.points[0][1]) <= 9

    def press(self, x, y, mods=frozenset()):
        if self._closes(x, y):
            self._end()
            return
        spot = self._next(x, y, mods)
        if not self.points or spot != self.points[-1]:
            self.points.append(spot)
        self.at = spot
        if self.most and len(self.points) == self.most:
            self._end()
            return
        self.say(tr("Click the next corner; / for any angle, a number for the length, Backspace takes one back, Enter or a click on the first one closes it") if self.closed
                 else tr("Click the next corner; / for any angle, a number for the length, Backspace takes one back, Enter or a double click ends it"))

    def move(self, x, y, mods=frozenset()):
        self.at = self.points[0] if self._closes(x, y) else self._next(x, y, mods)

    def double(self, x, y, mods=frozenset()):
        self._end()

    def key(self, name, mods=frozenset()):
        if name == "Backspace" and self.points:
            self.points.pop()
            return True
        if name == "Enter" and self.points:
            self._end()
            return True
        if name == "/":
            self.free = not self.free
            self.editor.say(Fact(tr("Any angle.") if self.free else tr("Along the axes and at 45 degrees.")))
            return True
        if name in tuple("0123456789.-") and self.points and self.at:
            box = self.canvas.ask(*self.at, name, self._typed, hint=tr("Length"))
            box.deselect()
            return True
        return False

    def _typed(self, text):
        try:
            far = read_length(text, self.editor.unit)
        except ValueError as exc:
            return str(exc)
        x0, y0 = self.points[-1]
        long = math.hypot(self.at[0] - x0, self.at[1] - y0)
        if not long or far <= 0:
            return tr("Move the pointer to where the line goes, then type how long it is.")
        self.points.append((x0 + round((self.at[0] - x0) / long * far), y0 + round((self.at[1] - y0) / long * far)))
        return None

    def _end(self):
        points, self.points = self.points, []
        if len(points) < (3 if self.closed else 2):
            self.editor.say(tr("That needs three corners or more.") if self.closed else tr("That needs two corners or more."))
            self.points = points
            return
        self.done(points)
        if self.canvas.tool is self:
            self.say(self.hint if self.points else tr("Click the first corner of the next one, Esc ends"))

    def cancel(self):
        if self.points:
            self.points = []
            self.say(tr("Click the first corner"))
            return True
        return False

    def paint(self, painter, view, palette):
        if not self.points:
            return
        layer = self.layer() if callable(self.layer) else self.layer
        chain = self.points + ([self.at] if self.at else [])
        if self.closed and len(chain) > 2:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(palette.colour(layer or "select", 0.2))
            painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(*p) for p in chain]))
            painter.setBrush(QtCore.Qt.NoBrush)
        painter.setPen(QtGui.QPen(palette.colour(layer or "select"), 1.8 / view.scale))
        painter.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*p) for p in chain]))
        _corner(painter, view, palette, self.points[0])
        if self.at and len(chain) > 1:
            far = math.dist(chain[-2], chain[-1])
            _words(painter, view, palette, self.at, self.length(far))

    def options(self):
        return self.rows() if self.rows else []


def _corner(painter, view, palette, at):
    r = 4 / view.scale
    painter.setPen(QtGui.QPen(palette.colour("select"), 1.5 / view.scale))
    painter.drawRect(QtCore.QRectF(at[0] - r, at[1] - r, 2 * r, 2 * r))


def _words(painter, view, palette, at, text):
    """A few words beside a place, as big on the screen whatever the zoom."""
    painter.save()
    painter.setWorldTransform(QtGui.QTransform())
    font = QtGui.QFont(painter.font())
    font.setPixelSize(12)
    painter.setFont(font)
    px, py = view.to_px(*at)
    wide = painter.fontMetrics().horizontalAdvance(text) + 10
    where = QtCore.QRectF(px + 12, py - 26, wide, 18)
    painter.setPen(QtCore.Qt.NoPen)
    painter.setBrush(palette.colour("paper", 0.85))
    painter.drawRoundedRect(where, 3, 3)
    painter.setPen(palette.colour("text"))
    painter.drawText(where, QtCore.Qt.AlignCenter, text)
    painter.restore()


class BoxTool(BoardTool):
    """Two opposite corners, or one and "40 x 30" typed. done(x1, y1, x2, y2)."""

    keys = tuple("0123456789.")

    def __init__(self, editor, name, done, layer=None, rows=None):
        super().__init__(editor)
        self.name, self.done, self.layer, self.rows = name, done, layer, rows
        self.first = self.at = None
        self.hint = tr("Click a corner")
        self.dragged = False

    def press(self, x, y, mods=frozenset()):
        spot = self.snap(x, y, mods)
        if self.first is None:
            self.first = self.at = spot
            self.say(tr("Click the opposite corner, or type the size: 40 x 30"))
        else:
            self._end(spot)

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods)

    def release(self, x, y, mods=frozenset()):
        spot = self.snap(x, y, mods)
        if self.first is not None and self.canvas.pixels(spot[0] - self.first[0], spot[1] - self.first[1]) > 12:
            self._end(spot)

    def _end(self, spot):
        first = self.first
        if spot[0] == first[0] or spot[1] == first[1]:
            return
        self.first = None
        self.say(self.hint)
        self.done(min(first[0], spot[0]), min(first[1], spot[1]), max(first[0], spot[0]), max(first[1], spot[1]))

    def key(self, name, mods=frozenset()):
        if self.first is None or name not in self.keys:
            return False
        box = self.canvas.ask(*(self.at or self.first), name, self._typed, hint=tr("Width x height"))
        box.deselect()
        return True

    def _typed(self, text):
        parts = text.lower().replace("*", "x").split("x")
        try:
            sizes = [read_length(one, self.editor.unit) for one in parts]
        except ValueError as exc:
            return str(exc)
        if len(sizes) == 1:
            sizes *= 2
        if len(sizes) != 2 or min(sizes) <= 0:
            return tr("Type a width and a height, for example 40 x 30.")
        x0, y0 = self.first
        x, y = self.at or (x0 + 1, y0 + 1)
        self._end((x0 + (sizes[0] if x >= x0 else -sizes[0]), y0 + (sizes[1] if y >= y0 else -sizes[1])))
        return None

    def cancel(self):
        if self.first is None:
            return False
        self.first = None
        self.say(self.hint)
        return True

    def paint(self, painter, view, palette):
        if self.first is None or self.at is None:
            return
        (x1, y1), (x2, y2) = self.first, self.at
        layer = self.layer() if callable(self.layer) else self.layer
        painter.setPen(QtGui.QPen(palette.colour(layer or "outline"), 1.8 / view.scale))
        painter.drawRect(QtCore.QRectF(min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)))
        _words(painter, view, palette, self.at, "%s x %s" % (self.length(abs(x2 - x1)), self.length(abs(y2 - y1))))

    def options(self):
        return self.rows() if self.rows else []


class RoundTool(BoardTool):
    """A centre and a point on the circle, or the diameter typed. done(x, y, radius)."""

    keys = tuple("0123456789.")

    def __init__(self, editor, name, done, layer=None, rows=None):
        super().__init__(editor)
        self.name, self.done, self.layer, self.rows = name, done, layer, rows
        self.first = self.at = None
        self.hint = tr("Click the middle")

    def press(self, x, y, mods=frozenset()):
        spot = self.snap(x, y, mods)
        if self.first is None:
            self.first = self.at = spot
            self.say(tr("Click a point on the circle, or type its diameter"))
        elif spot != self.first:
            self._end(math.dist(spot, self.first))

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods)

    def _end(self, radius):
        (x, y), self.first = self.first, None
        self.say(self.hint)
        self.done(x, y, int(round(radius)))

    def key(self, name, mods=frozenset()):
        if self.first is None or name not in self.keys:
            return False
        self.canvas.ask(*(self.at or self.first), name, self._typed, hint=tr("Diameter")).deselect()
        return True

    def _typed(self, text):
        try:
            size = read_length(text, self.editor.unit)
        except ValueError as exc:
            return str(exc)
        if size <= 0:
            return tr("A diameter is more than 0.")
        self._end(size / 2)
        return None

    def cancel(self):
        if self.first is None:
            return False
        self.first = None
        self.say(self.hint)
        return True

    def paint(self, painter, view, palette):
        if self.first is None or self.at is None:
            return
        r = math.dist(self.first, self.at)
        layer = self.layer() if callable(self.layer) else self.layer
        painter.setPen(QtGui.QPen(palette.colour(layer or "outline"), 1.8 / view.scale))
        painter.drawEllipse(QtCore.QPointF(*self.first), r, r)
        _words(painter, view, palette, self.at, tr("{size} across", size=self.length(2 * r)))

    def options(self):
        return self.rows() if self.rows else []


class SpotTool(BoardTool):
    """One click, one thing: done(x, y). `ghost(x, y)` -> primitives shown on the pointer."""

    def __init__(self, editor, name, hint, done, ghost=None, rows=None, exact=False):
        super().__init__(editor)
        self.name, self.hint, self.done, self.ghost, self.rows, self.exact = name, hint, done, ghost, rows, exact
        self.at = None

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        self.at = (int(x), int(y)) if self.exact else self.snap(x, y, mods)
        self.done(*self.at)

    def paint(self, painter, view, palette):
        if self.at and self.ghost:
            draw.paint_items(painter, [draw.Item(None, "x", self.ghost(*self.at))], palette, view.scale, None, 0, 0.8, "select")

    def options(self):
        return self.rows() if self.rows else []


class GatherTool(BoardTool):
    """Airwires clicked one after the other (again: not this one); Enter: done([net, ...])."""

    def __init__(self, editor, name, hint, done):
        super().__init__(editor)
        self.name, self.hint, self.first, self.done, self.nets = name, hint, hint, done, []
        self.keys = ("Enter", "Backspace")

    def press(self, x, y, mods=frozenset()):
        wire = self.editor.airwire_at(x, y, self.reach * 1.6)
        if wire is None:
            return self.editor.say(tr("Click on an airwire."))
        if wire[0] in self.nets:
            self.nets.remove(wire[0])
        else:
            self.nets.append(wire[0])
        self._told()

    def _told(self):
        self.say(trn("{nets}. Enter routes it", "{nets}. Enter routes them", len(self.nets), nets=", ".join(self.nets)) if self.nets else self.first)
        self.update()

    def key(self, name, mods=frozenset()):
        if name == "Enter":
            if self.nets:
                nets, self.nets = self.nets, []
                self.done(nets)
                self._told()
            else:
                self.editor.say(tr("Click on an airwire first."))
            return True
        if name == "Backspace" and self.nets:
            self.nets.pop()
            self._told()
            return True
        return False

    def cancel(self):
        if not self.nets:
            return False
        self.nets = []
        self._told()
        return True

    def paint(self, painter, view, palette):
        painter.setPen(QtGui.QPen(palette.colour("select"), 2.4 / view.scale))
        painter.drawLines([QtCore.QLineF(*a, *b) for net, a, b, *_ in self.editor.live.wires.airwires() if net in self.nets])


class MeasureTool(BoardTool):
    """The distance between two places; it takes pads, vias, ends of traces and corners of the outline exactly."""

    name = tr("Measure")
    hint = tr("Click the first place")
    command = "Fission180_ElecPcbMeasure"

    def __init__(self, editor):
        super().__init__(editor)
        self.first = self.second = self.at = None

    def _spot(self, x, y, mods):
        if ALT in mods:
            return int(x), int(y)
        reach, best = self.reach * 1.6, None
        for spot in self.editor.exact_places(x, y, reach):
            far = math.dist(spot, (x, y))
            if far <= reach and (best is None or far < best[0]):
                best = far, spot
        return best[1] if best else self.snap(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        spot = self._spot(x, y, mods)
        if self.first is None or self.second is not None:
            self.first, self.second = spot, None
            self.say(tr("Click the second place"))
        else:
            self.second = spot
            self._tell(spot)

    def move(self, x, y, mods=frozenset()):
        self.at = self._spot(x, y, mods)
        if self.first is not None and self.second is None:
            self._tell(self.at)

    def _tell(self, to):
        dx, dy = to[0] - self.first[0], to[1] - self.first[1]
        far = math.hypot(dx, dy)
        words = []
        for unit in (self.editor.unit, "mm" if self.editor.unit != "mm" else "mil"):
            words.append("%s   X %s   Y %s" % tuple(length_text(v, unit) for v in (far, abs(dx), abs(dy))))
        self.say("   =   ".join(words))

    def cancel(self):
        if self.first is None:
            return False
        self.first = self.second = None
        self.say(self.hint)
        return True

    def paint(self, painter, view, palette):
        to = self.second or self.at
        if self.first is None or to is None:
            if self.at:
                _corner(painter, view, palette, self.at)
            return
        painter.setPen(QtGui.QPen(palette.colour("select"), 1.6 / view.scale))
        painter.drawLine(QtCore.QLineF(*self.first, *to))
        _corner(painter, view, palette, self.first)
        _corner(painter, view, palette, to)
        _words(painter, view, palette, to, self.length(math.dist(self.first, to)))
