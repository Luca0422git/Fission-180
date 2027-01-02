# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the pointer does in the Library editor: move, put a pin, put a pad, connect. Drawn shapes: electronics_sch_tools.ShapeTool."""

from . import electronics_draw as draw
from . import electronics_library_draw as lib_draw
from .ecad import lib_ops
from .electronics_canvas import SHIFT
from .electronics_sch_tools import PageTool
from .i18n import tr


class MoveTool(PageTool):
    """Moves what is chosen; a drag, or M and a click. R turns it, Y turns it over. In the 3D views it moves the model."""

    name = tr("Move")
    keys = ("R", "Space", "Y")
    WAIT = tr("Move: click what to move")
    GO = tr("Click to put it down; R or a right click turns it, Y turns it over, Esc leaves it")

    def __init__(self, page, keys=(), drag=False, view=""):
        super().__init__(page)
        self.taken, self.by_drag, self.view = list(keys), drag, view
        self.hint = self.GO if self.taken else self.WAIT
        self.held_at, self.at, self.turns, self.flip = None, None, 0, False
        self.ghost, self.shown = [], None

    def start(self):
        if self.taken and not self.by_drag and self.canvas.at is not None:
            self._take(*self.canvas.at)

    def _take(self, x, y):
        self.held_at = self.at = self.snap(x, y)
        if self.view == "" and self.page.view == "model":
            self.view = self.page.model_view_at(x, y)
        self.say(self.GO)

    def press(self, x, y, mods=frozenset()):
        if self.held_at is not None:
            if not self.by_drag:
                self.move(x, y, mods)
                self.finish()
            return
        if not self.taken:
            found = self.canvas.pick(x, y)
            if not found:
                return
            self.taken = list(self.canvas.selection) if found[0] in self.canvas.selection else [found[0]]
            self.canvas.choose(self.taken)
        self._take(x, y)

    def move(self, x, y, mods=frozenset()):
        if self.held_at is None:
            self.canvas.hover(self.canvas.pick(x, y))
            return
        self.at = self.snap(x, y, mods)
        self._show()

    def release(self, x, y, mods=frozenset()):
        if self.held_at is not None and (self.by_drag or self.at != self.held_at):
            self.move(x, y, mods)
            self.finish()

    def right(self, x, y, mods=frozenset()):
        return self.key("R", mods)

    def key(self, name, mods=frozenset()):
        if self.held_at is None or self.page.view == "model":
            return False
        if name in ("R", "Space"):
            self.turns = (self.turns + (-1 if SHIFT in mods else 1)) % 4
        elif name == "Y":
            self.flip = not self.flip
        elif name == "Enter":
            self.finish()
        else:
            return False
        self._show()
        return True

    def how(self):
        """What move_things() is asked for."""
        down = self.page.view != "symbol"
        dx, dy = self.at[0] - self.held_at[0], self.at[1] - self.held_at[1]
        about = self.held_at if down else (self.held_at[0], -self.held_at[1])
        return dict(dx=dx, dy=dy if down else -dy, turns=self.turns, flip=self.flip, about=about)

    def _show(self):
        now = (self.at, self.turns, self.flip)
        if self.held_at is None or now == self.shown:
            return
        self.shown = now
        page = self.page
        if page.view == "model":
            dx, dy = self.at[0] - self.held_at[0], self.at[1] - self.held_at[1]
            spot = page.models.spots().get(self.view)
            self.ghost = []
            if spot is not None:
                ring = lib_draw._rect(spot[0] + dx, spot[1] + dy, spot[2] + dx, spot[3] + dy)
                self.ghost = [draw.Item(None, "model", [("line", ring + [ring[0]], 0, "ghost")])]
            self.update()
            return
        owner = page.drawing.copy()
        try:
            lib_ops.move_things(owner, self.taken, **self.how())
        except lib_ops.NotPossible as exc:
            self.canvas.tell(str(exc))
            return
        self.ghost = page.items_of(owner, set(self.taken))
        self.canvas.lift(self.taken)
        self.update()

    def finish(self):
        moved = self.held_at is not None and (self.at != self.held_at or self.turns or self.flip)
        keys, how, held = self.taken, self.how() if moved else None, (self.held_at, self.at, self.view)
        self._drop()
        self.canvas.stop(self)
        if moved and self.page.view == "model":
            self.page.move_model(held[2], held[1][0] - held[0][0], held[1][1] - held[0][1])
        elif moved:
            self.page.do(tr("Move"), lib_ops.move, self.page.side, keys, **how)

    def _drop(self):
        self.held_at = self.at = self.shown = None
        self.ghost = []
        self.canvas.lift(())

    def cancel(self):
        return False

    def stop(self):
        self._drop()

    def paint(self, painter, view, palette):
        if self.ghost:
            draw.paint_items(painter, self.ghost, palette, view.scale, own="ghost" if self.page.view == "model" else None)


class PutTool(PageTool):
    """A pin or a pad hangs on the pointer: every click puts one down. `make(x, y, turns)` does it; `ghost(x, y, turns)`: its Items."""

    keys = ("R", "Space")

    def __init__(self, page, name, hint, make, ghost):
        super().__init__(page)
        self.name, self.hint, self.make, self.ghost_of = name, hint, make, ghost
        self.at, self.turns = None, 0

    def start(self):
        if self.canvas.at is not None:
            self.at = self.snap(*self.canvas.at)

    def move(self, x, y, mods=frozenset()):
        self.at = self.snap(x, y, mods)

    def press(self, x, y, mods=frozenset()):
        self.move(x, y, mods)
        self.make(*self.at, self.turns)

    def right(self, x, y, mods=frozenset()):
        return self.key("R", mods)

    def key(self, name, mods=frozenset()):
        if name in ("R", "Space"):
            self.turns = (self.turns + (-1 if SHIFT in mods else 1)) % 4
            return True
        return False

    def paint(self, painter, view, palette):
        if self.at is not None:
            draw.paint_items(painter, self.ghost_of(*self.at, self.turns), palette, view.scale, own="ghost", alpha=0.8)


class ConnectTool(PageTool):
    """Connect: the pin that is marked in the table goes to the pad that is clicked; then the next open pin is marked."""

    name = tr("Connect")

    def __init__(self, page):
        super().__init__(page)
        self.hint = page.connect_hint()

    def move(self, x, y, mods=frozenset()):
        self.canvas.hover([key for key in self.canvas.pick(x, y) if key[0] == "pad"][:1])

    def press(self, x, y, mods=frozenset()):
        found = [key for key in self.canvas.pick(x, y) if key[0] == "pad"]
        if found:
            self.page.connect_pad(found[0][1], SHIFT in mods)
            self.say(self.page.connect_hint())
