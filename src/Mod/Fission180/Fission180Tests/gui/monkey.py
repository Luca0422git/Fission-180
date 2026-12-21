# SPDX-License-Identifier: LGPL-2.1-or-later
"""A careless user: random clicks, keys, commands, menus, Undo and Redo, in an order nobody
planned (but the same for a seed), over a small design.

After every action: no error, no traceback, no window of FreeCAD's own. Every 15 actions the user
gives up: Esc (as often as a person would) leaves no command open; the design is whole (no body
that was built is broken by itself) and Undo still works. run(name, seed, actions).
MONKEY_SEED and MONKEY_ACTIONS try others; the log names every action, so a failure is played
again with the same seed."""

import os
import random

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import command_sweep as sweep
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import timeline_input as t
from Fission180Tests.gui import widget_input as w

s = sweep.s
Q = QtCore.Qt
# commands that leave the program, start the AI or a workspace of their own
NOT = ("AI", "Rebuild", "VR", "Add-on", "3D Print", "Export", "Save As", "Report", "Drawing")
TABS = ("solid", "surface", "sheet_metal")
KEYS = [Q.Key_Escape, Q.Key_Return, Q.Key_Tab, Q.Key_Delete, Q.Key_Space, Q.Key_F6, Q.Key_Backspace]
LETTERS = "eqfmhljcrdtxopsivb0123459.-"


class Monkey:
    def __init__(self, seed, actions):
        self.r = random.Random(seed)
        self.left = actions
        self.log = []

    # -- what it can do -----------------------------------------------------------------
    def command(self):
        label, resolved = self.r.choice(self.commands)
        self.say("command %s" % label)
        from fission180 import ribbon_ui

        ribbon_ui.run(resolved, label)

    def sketching(self):
        """A drawing or changing tool of the open sketch."""
        label, resolved = self.r.choice(self.sketch_commands)
        self.say("sketch command %s" % label)
        from fission180 import ribbon_ui

        ribbon_ui.run(resolved, label)

    def click_view(self):
        gl = h.gl_widget()
        x = self.r.randint(40, max(41, gl.width() - 40))
        y = self.r.randint(40, max(41, gl.height() - 40))
        if self.r.random() < 0.7:  # mostly on the part, as a person aims
            box = self.r.choice(s["points"])
            at = h.screen_point(box)
            if at is not None and gl.rect().contains(at):
                x, y = at.x(), at.y()
        mods = self.r.choice([Q.NoModifier] * 4 + [Q.ControlModifier])
        double = self.r.random() < 0.15
        self.say("%s at %d, %d%s" % ("double click" if double else "click", x, y,
                                     " with Ctrl" if mods != Q.NoModifier else ""))
        pos = QtCore.QPoint(x, y)
        h.move(pos)
        if double:
            sweep.QtTest.QTest.mouseDClick(gl, Q.LeftButton, mods, pos)
        else:
            sweep.QtTest.QTest.mouseClick(gl, Q.LeftButton, mods, pos)

    def drag_view(self):
        gl = h.gl_widget()
        a, b = [
            QtCore.QPoint(self.r.randint(60, gl.width() - 60), self.r.randint(60, gl.height() - 60))
            for _ in range(2)
        ]
        self.say("drag %s to %s" % (a.toTuple(), b.toTuple()))
        test = sweep.QtTest.QTest
        h.move(a)
        test.mousePress(gl, Q.LeftButton, Q.NoModifier, a)
        for i in range(1, 5):
            h.move(a + (b - a) * (i / 4.0))
        test.mouseRelease(gl, Q.LeftButton, Q.NoModifier, b)

    def key(self):
        if self.r.random() < 0.5:
            key = self.r.choice(KEYS)
            self.say("key %s" % key.name)
        else:
            key = self.r.choice(LETTERS)
            self.say("key %r" % key)
        h.keyboard(key)

    def typed(self):
        text = self.r.choice(["0", "-5", "12", "1e9", "abc", "3/0", "0.0001", "", "10 in", "5,5"])
        self.say("type %r, Enter" % text)
        h.keyboard_text(text + "\n")

    def undo(self):
        n = self.r.randint(1, 3)
        self.say("Ctrl+Z x%d" % n)
        for _ in range(n):
            t.ctrl("Z")
            h.settle("the undo")

    def redo(self):
        self.say("Ctrl+Y")
        t.ctrl("Y")

    def esc(self):
        self.say("Esc")
        h.press(Q.Key_Escape)

    def browser(self):
        from fission180 import browser_core

        tree = t.tree()
        items = [i for i in browser_core.tree_items(tree)]
        item = self.r.choice(items)
        label = item.text(1)
        tree.scrollToItem(item)
        pos = tree.eye_point(item) if self.r.random() < 0.3 else tree.label_point(item)
        how = self.r.choice(["click", "click", "double", "menu"])
        self.say("browser %s: %s" % (label, how))
        self.on(tree.viewport(), pos, how)

    def timeline(self):
        buttons = [b for b in t.tl()._buttons if b.isVisible()]
        if not buttons:
            return
        b = self.r.choice(buttons)
        how = self.r.choice(["click", "double", "menu"])
        self.say("timeline %s: %s" % (getattr(b.item, "display", "group"), how))
        self.on(b, w.center(b), how)

    def on(self, widget, pos, how):
        if how == "click":
            w.click(widget, pos)
        elif how == "double":
            w.double_click(widget, pos)
        else:
            texts = [x[0] for x in w.menu_texts(widget, pos) if x[0]]
            texts = [x for x in texts if not any(n in x for n in NOT) and x not in sweep_submenus()]
            if texts:
                entry = self.r.choice(texts)
                self.log[-1] += " > %s" % entry
                print("[Fission 180] monkey:    > %s" % entry, flush=True)
                h.settle("the menu")
                w.right_click(widget, pos, entry)

    # -- the round ----------------------------------------------------------------------
    def say(self, text):
        self.log.append(text)
        print("[Fission 180] monkey: %s" % text, flush=True)

    def act(self):
        choices = (
            [self.command] * 5 + [self.click_view] * 8 + [self.drag_view] * 2 + [self.key] * 4
            + [self.typed] * 3 + [self.undo] * 2 + [self.redo] + [self.esc] * 2
            + [self.browser] * 3 + [self.timeline] * 2
        )
        if h.in_sketch() is not None:
            choices += [self.sketching] * 9 + [self.click_view] * 8
        what = self.r.choice(choices)
        if h.in_sketch() is None and what == self.click_view and self.r.random() < 0.1:
            what = self.command
        entry = []

        def in_modal():
            menu = QtWidgets.QApplication.activePopupWidget()
            if menu is not None and QtWidgets.QApplication.activeModalWidget() is None:
                return h.close_menus()
            entry.extend(h.popups())
            key = self.r.choice([Q.Key_Escape, Q.Key_Return])
            window = QtWidgets.QApplication.activeModalWidget()
            print("[Fission 180] monkey:    window %s: %s" % (entry, key.name), flush=True)
            h.settle("the window")
            sweep.QtTest.QTest.keyClick(window.focusWidget() or window, key)
            if window.isVisible():
                h.close_modals()

        if what in (self.browser, self.timeline):  # (their menus answer themselves)
            wait = lambda: QtWidgets.QApplication.activeModalWidget() is not None
        else:
            wait = sweep._modal
        with sweep.each_time(wait, in_modal, "the monkey's action"):
            what()
            h.settle("the action")
        for window in list(h.popups()):
            h.close_popups()
        sweep._main_window_active()
        native = [x for x in h.new_errors()]
        h.check("no error after: %s" % " | ".join(self.log[-6:]), not native, native)
        if native:
            h.shot("error-%d" % len(self.log))

    def give_up(self):
        for _ in range(4):
            if not sweep.left_open():
                break
            h.press(Q.Key_Escape)
            h.settle("Esc")
        if h.in_sketch() is not None:
            h.ribbon("Finish Sketch")
            h.settle("the sketch to be finished")
        left = sweep.left_open()
        h.check("Esc ends everything after: %s" % " | ".join(self.log[-16:]), not left, left)
        if left:
            sweep.clean()
        native = h.new_errors()
        h.check("no error while giving up", not native, native)


def sweep_submenus():
    return ("Move to Component", "Opacity Control")


def run(name, seed, actions=60, in_sketch=False):
    seed = int(os.environ.get("MONKEY_SEED") or seed)
    actions = int(os.environ.get("MONKEY_ACTIONS") or actions)
    monkey = Monkey(seed, actions)

    def setup():
        from fission180 import ribbon_config as cfg, ribbon_ui

        Gui.activateWorkbench("Fission180Workbench")
        sweep.no_outside()
        sweep.build()
        V = App.Vector
        s["points"] = [
            V(20, 15, 10), V(35, 25, 10), V(20, 0, 5), V(40, 15, 5), V(12, 10, 10), V(0, 0, 10),
            V(40, 0, 10), V(20, 0, 10), V(70, 0, 10), V(70, 0, 0), V(20, 60, 5), V(40, 60, 2),
        ]
        available = set(Gui.listCommands())
        found, sketch = {}, {}
        for tab in cfg.TABS:
            if tab["id"] not in TABS + ("sketch",):
                continue
            into = sketch if tab["id"] == "sketch" else found
            for grp in tab["groups"]:
                for entry in cfg.iter_items(grp["items"]):
                    resolved = ribbon_ui.resolve(entry["command"], available)
                    if resolved and resolved[0] != "__menu__":
                        if not any(n in entry["label"] for n in NOT):
                            into[entry["label"]] = resolved
        monkey.commands = sorted(found.items())
        monkey.sketch_commands = sorted(sketch.items())
        if in_sketch:  # most of the round inside a sketch
            monkey.commands = [c for c in monkey.commands if c[0] == "Create Sketch"]
        steps = []
        for i in range(actions // 15):
            steps += [_step(monkey.act, "act_%d_%d" % (i, j)) for j in range(15)]
            steps.append(_step(monkey.give_up, "give_up_%d" % i))
        h.add_steps(steps)

    h.run(name, [setup], paced_by="state")


def _step(fn, name):
    def step():
        doc = App.ActiveDocument
        if doc is None or Gui.ActiveDocument is None:
            sweep.build()
        fn()

    step.__name__ = name
    step.timeout_s = 120
    return step
