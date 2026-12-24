# SPDX-License-Identifier: LGPL-2.1-or-later
"""Route Differential Pair and Route Multiple in the 2D PCB (ecad/route_bundle.py draws the traces)."""

import copy
import math

from . import electronics_draw as draw
from .compat import QtCore
from .ecad import board_ops, model, place, route_bundle
from .electronics_pcb_draw import _shape_prims, title
from .electronics_pcb_tools import BoardTool
from .progress_window import ProgressWindow


class BundleTool(BoardTool):
    """A click on a pad of a pair begins; Route Multiple gathers pads first, and Enter begins. Then each click fixes the
    corners so far, and one on the pads at the other end finishes it. Space: a via for each, and on the other layer they go on;
    with Shift the two of a pair change places there. Pads that are the other way round get such vias by themselves."""

    SETTLE_MS = 60

    def __init__(self, editor, multiple=False):
        super().__init__(editor)
        self.multiple = multiple
        self.name = "Route Multiple" if multiple else "Route Differential Pair"
        self.first = ("Click the pads that the traces begin at, one after the other, then press Enter" if multiple
                      else "Click a pad of a pair: its signals are named alike but for P and N, or + and -, at the end")
        self.hint = self.first
        self.keys = ("Backspace", "Enter", "Space", "Shift+Space", "Ctrl+Up", "Ctrl+Down")
        self.gathered = []  # [(footprint, pad)]
        self.bundle = None
        self.how = editor.bundles[multiple]
        self._again = QtCore.QTimer(self.canvas)
        self._again.setSingleShot(True)
        self._again.setInterval(self.SETTLE_MS)
        self._again.timeout.connect(self.settle)

    @property
    def busy(self):
        return self.bundle is not None

    # -- the start
    def _pad_at(self, x, y):
        """(footprint, pad, where): the pad there, or the one that the airwire there begins at."""
        editor, layer = self.editor, self.editor.look.active
        spots = [(x, y, self.reach)]
        wire = editor.airwire_at(x, y, self.reach)
        if wire is not None:
            a, b = wire[1], wire[2]
            spots.append((*(a if math.dist(a, (x, y)) <= math.dist(b, (x, y)) else b), 0))
        for px, py, reach in spots:
            for layer_ in [layer] + [one for one in (editor.board.copper[0], editor.board.copper[-1]) if one != layer]:
                fp, pad = route_bundle._pad_there(editor_world(editor), px, py, layer_, reach)
                if pad is not None:
                    if layer_ not in board_ops.pad_layers(pad, editor.board.copper):
                        continue
                    if layer_ != layer:
                        editor.set_active(layer_)
                    return fp, pad
        return None, None

    def _begin(self, x, y):
        editor = self.editor
        fp, pad = self._pad_at(x, y)
        if self.multiple:
            if pad is None:
                return editor.say("Click a pad, or an airwire near the pad it begins at.")
            if any(one is pad for _f, one in self.gathered):
                self.gathered = [pair for pair in self.gathered if pair[1] is not pad]
            elif not pad.net or any(one.net == pad.net for _f, one in self.gathered):
                return editor.say("Each trace of the bundle is of a signal of its own." if pad.net else "This pad has no signal.")
            else:
                self.gathered.append((fp, pad))
            count = len(self.gathered)
            self.say(self.first if not count else "%d pad%s: click more, or press Enter to draw the traces" % (count, "" if count == 1 else "s"))
            return self.update()
        if pad is None:
            return editor.say("Click a pad of a differential pair.")
        try:
            self.bundle = route_bundle.pair(editor.design, *map(round, place.pad_position(fp, pad)), editor.look.active, state=editor.live.state)
            self._sized()
        except ValueError as exc:
            self.bundle = None
            return editor.say(str(exc))
        self._begun()

    def _start_multiple(self):
        try:
            self.bundle = route_bundle.Bundle(self.editor.design, self.gathered, self.editor.look.active, state=self.editor.live.state)
            self._sized()
        except ValueError as exc:
            self.bundle = None
            return self.editor.say(str(exc))
        self._begun()

    def _sized(self):
        width, gap = self.how["width"], self.how["gap"]
        if width or gap:
            self.bundle.set_sizes(width or self.bundle.typed[0], gap or self.bundle.typed[1])

    def _begun(self):
        self.canvas.hover(None)
        if self.canvas.at is not None:
            self.bundle.move(*map(int, self.canvas.at), self.reach, quick=True)
            self._again.start()
        self._say()
        self.editor.options_changed()
        self.update()

    # -- the pointer
    def _goal(self, x, y, mods):
        return (int(x), int(y)) if self.bundle._pads_there(int(x), int(y), self.reach) is not None else self.snap(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        if not self.busy:
            return self._begin(x, y)
        made = self.bundle.move(*self._goal(x, y, mods), self.reach)
        if self.bundle.swapped:
            made = self._cross_over(x, y) or made
        if not made.legal:
            self.editor.say(made.why)
        elif self.bundle.fix():
            return self._done()
        self._say()
        self.update()

    def _cross_over(self, x, y):
        """The pads there are the other way round: vias on the way, where there is room."""
        wait = ProgressWindow("Looking for room for vias...", cancel="Stop", name="Fission180ElecCrossing", after_ms=400)

        def stopped():
            wait.pump()
            return wait.cancelled()

        try:
            return self.bundle.cross_over(int(x), int(y), self.reach, stopped=stopped)
        except ValueError as exc:
            self.bundle.proposal.why = str(exc)
            return None
        finally:
            wait.close()

    def change_layer(self, layer=None, cross=False):
        editor = self.editor
        if not self.busy:
            copper = editor.design.board.copper
            return editor.set_active(layer or copper[(copper.index(editor.look.active) + 1) % len(copper)])
        try:
            self.bundle.change_layer(layer, cross)
        except ValueError as exc:
            editor.say(str(exc))
        self._layer_now()
        self._again.start()
        self._say()
        editor.options_changed()
        self.update()

    def _layer_now(self):
        if self.bundle.layer != self.editor.look.active:
            self.editor.set_active(self.bundle.layer)

    def middle(self, x, y, mods=frozenset()):
        return self.key("Space", mods)

    def move(self, x, y, mods=frozenset()):
        if not self.busy:
            self.canvas.hover(self.canvas.pick(x, y, lambda key: self.editor.kind_of(key) == "footprint"))
            return
        self.bundle.move(*self._goal(x, y, mods), self.reach, quick=True)
        self._again.start()
        self._say()

    def settle(self):
        """The pointer stands still: the exact way."""
        try:
            if self.busy and self.bundle.goal:
                self.bundle.move(*self.bundle.goal)
                self._say()
                self.editor.options_changed()
                self.update()
        except Exception as exc:
            from . import warn

            warn("electronics, routing: %s" % exc)

    def _say(self):
        bundle, made = self.bundle, self.bundle.proposal
        if bundle.swapped:
            return self.say("%s   These pads are the other way round: a click crosses the two over vias on the way" % ", ".join(bundle.nets))
        if not made.legal and bundle.done and not bundle.fixed and bundle.goal:
            via = bundle.done[-1].vias[0]
            if math.dist((via.x, via.y), bundle.goal[:2]) < 3_000_000:  # (the pointer is still at the vias)
                return self.say("%s   On %s now. Click where the traces go on, Backspace: without these vias" % (
                    ", ".join(bundle.nets), title(self.editor.design.board, bundle.layer)))
        if not made.legal:
            return self.say("%s   %s" % (", ".join(bundle.nets), made.why))
        self.say("%s   %s%s" % (", ".join(bundle.nets), self._long(), ".   Click to end it here" if made.reached else
                                  ".   Click to fix the corners, Space: vias and the other side, Backspace: back, Enter: it ends at the last click"))

    def _long(self):
        long = self.bundle.lengths()
        if self.multiple:
            return "up to %s long" % self.length(round(max(long.values())))
        return "%s and %s long, skew %s" % (*[self.length(round(one)) for one in long.values()], self.length(round(self.bundle.skew)))

    # -- the end
    def _done(self):
        bundle, self.bundle = self.bundle, None
        self._again.stop()
        arrived, self.gathered = bundle.arrived is not None, []
        said = ""
        if bundle.lead is not None or bundle.done:
            bundle.proposal = bundle.kept() or route_bundle.Proposal()
            long = bundle.lengths()
            said = "%s: %s. " % (", ".join(bundle.nets), "; ".join(self.length(round(v)) for v in long.values()) + (
                "" if self.multiple else " long, skew %s" % self.length(round(bundle.skew))))
            self.editor.edit(self.name, bundle.commit, ("board", "board_tracks", "board_vias", "board_zones"))
        self.say((said if arrived else said and said + "Route Manual goes on from there. ") + self.first)
        self.editor.options_changed()
        self.update()

    def double(self, x, y, mods=frozenset()):
        if self.busy:
            self._done()

    def key(self, name, mods=frozenset()):
        if name == "Enter":
            if self.busy:
                self._done()
            elif self.multiple and self.gathered:
                self._start_multiple()
            return True
        if name == "Backspace" and self.busy:
            if not self.bundle.back():
                self.cancel()
            else:
                self._layer_now()
                self._say()
                self.update()
            return True
        if name in ("Space", "Shift+Space"):
            self.change_layer(None, name != "Space")
            return True
        if name in ("Ctrl+Up", "Ctrl+Down"):
            copper = self.editor.design.board.copper
            now = copper.index(self.bundle.layer if self.busy else self.editor.look.active)
            self.change_layer(copper[max(0, min(len(copper) - 1, now + (-1 if name == "Ctrl+Up" else 1)))])
            return True
        return False

    def cancel(self):
        """The loose piece goes; what was clicked stays."""
        if self.busy:
            self._done()
            return True
        if self.gathered:
            self.gathered = []
            self.say(self.first)
            self.update()
            return True
        return False

    def stop(self):
        if self.busy:
            self._done()
        self._again.stop()

    def redraw(self):
        if not self.editor.own_change:
            self.bundle, self.gathered = None, []

    # -- the picture and the panel
    def paint(self, painter, view, palette):
        editor, picture = self.editor, self.editor.picture
        pads = self.bundle.pads if self.busy else self.gathered
        state = editor.live.state
        marked = [prim for _fp, pad in pads for item in state.on(editor.look.active) if item.thing is pad for prim in _shape_prims(item.shape)]
        if marked:
            draw.paint_items(painter, [draw.Item(None, "x", marked)], palette, view.scale, "probe", 1.5, 0.6)
        if not self.busy:
            return
        made = self.bundle.proposal
        if not made.legal or not made.tracks:
            made = self.bundle.kept() or made
        before = []
        for one in self.bundle.pieces():
            one = copy.copy(one)
            one.uid = ""
            before += picture.items_of("via" if isinstance(one, model.Via) else "track", one)
        for each in picture.scene.layers:
            those = [one for one in before if one.layer == each.name]
            if those:
                draw.paint_items(painter, those, palette, view.scale, None, 0.0, None, each.colour)
        layer = next((one for one in picture.scene.layers if one.name == self.bundle.layer), None)
        items = []
        for track in made.tracks:
            track = copy.copy(track)
            track.uid = ""
            items += picture.items_of("track", track)
        if items and layer is not None:
            wide = [("line", [(t.x1, t.y1), (t.x2, t.y2)], t.width + 2 * self.bundle.gap, None) for t in made.tracks]
            draw.paint_items(painter, [draw.Item(None, "x", wide)], palette, view.scale, layer.colour, 0, 0.18)
            draw.paint_items(painter, items, palette, view.scale, None, 0.0, None, layer.colour)

    def _set(self, key):
        def put(value):
            old = self.how[key]
            self.how[key] = value
            try:
                if self.busy:
                    self.bundle.set_sizes(self.how["width"], self.how["gap"])
                    if self.canvas.at is not None:
                        self.bundle.move(*map(int, self.canvas.at), self.reach)
                    self._say()
            except ValueError:
                self.how[key] = old
                raise
            self.editor.options_changed()
            self.update()

        return put

    def options(self):
        from .electronics_pcb_panels import Row

        editor, bundle = self.editor, self.bundle
        width, gap = (bundle.width, bundle.gap) if bundle else (self.how["width"], self.how["gap"])
        rows = [Row("Signals", "info", ", ".join(bundle.nets) if bundle else ", ".join(pad.net for _f, pad in self.gathered) or "none yet"),
                Row("Layer", "info", title(editor.design.board, bundle.layer if bundle else editor.look.active)),
                Row("Width", "length", width, self._set("width"), hint="0: that of the net class"),
                Row("Gap", "length", gap, self._set("gap"), hint="0: that of the net class")]
        if bundle and bundle.proposal.legal and bundle.proposal.lines:
            rows += [Row("Length of %s" % net, "info", self.length(round(long))) for net, long in bundle.lengths().items()]
            rows.append(Row("Skew", "info", self.length(round(bundle.skew)), hint="The longest less the shortest"))
        return rows


def editor_world(editor):
    """What _pad_there asks of a World: the items of the board as it is now."""
    class There:
        items = editor.live.state
        board = editor.design.board

    return There
