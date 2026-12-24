# SPDX-License-Identifier: LGPL-2.1-or-later
"""The drawing surface of the electronics editors (electronics_draw.py, electronics_canvas.py) without a screen: Qt's
"offscreen" platform, no FreeCAD window. Run with FreeCAD's own Python by unit/test_ecad_canvas_qt.py."""

import os
import random
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fission180.compat import QtCore, QtGui, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from fission180 import electronics_canvas as c  # noqa: E402
from fission180 import electronics_draw as d  # noqa: E402
from fission180.ecad import model  # noqa: E402

MM = 1_000_000


def box(x, y, w, h):
    return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]


def scene():
    """Two wires, a filled square on another layer over one of them, an outlined symbol (zone) and a text."""
    return d.Scene(
        [d.Layer("low", "wire"), d.Layer("high", "symbol"), d.Layer("text", "text", pickable=True)],
        [
            d.Item("w1", "low", [("line", [(0, 0), (10 * MM, 0)], 200_000, None)]),
            d.Item("w2", "low", [("line", [(0, 5 * MM), (10 * MM, 5 * MM), (10 * MM, 10 * MM)], 0, None)]),
            d.Item("sq", "high", [("area", [box(4 * MM, -MM, 2 * MM, 2 * MM)], None)]),
            d.Item("sym", "high", [("line", box(20 * MM, 0, 10 * MM, 10 * MM) + [(20 * MM, 0)], 0, None)], zone=box(20 * MM, 0, 10 * MM, 10 * MM)),
            d.Item("t", "text", [("text", 25 * MM, 5 * MM, "R1", MM, None, 0, "middle", "middle")]),
            d.Item(None, "text", [("line", [(0, 0), (30 * MM, 30 * MM)], 0, "#ff0000")]),
        ],
    )


def canvas(size=(800, 600), **more):
    made = c.Canvas(scene(), look="dark", **more)
    made.resize(*size)
    made.fit()
    return made


class Told(unittest.TestCase):
    """The line under the picture: orange only for what needs attention, good news in the colour of all text."""

    def test_colours(self):
        page = c.EditorPage(canvas())
        page.resize(900, 600)
        self.addCleanup(page.deleteLater)

        def colour():
            page.grab()
            picture = page.words.grab().toImage()
            found = {}
            for x in range(picture.width()):
                for y in range(picture.height()):
                    one = picture.pixelColor(x, y)
                    found[one.name()] = found.get(one.name(), 0) + 1
            return [name for name in ("#ffb74d", "#c3cad4") if found.get(name)]

        page._hint("Click a pad")
        self.assertEqual(colour(), ["#c3cad4"])
        page.tell("There is no room for a via here.")
        self.assertEqual(colour(), ["#ffb74d"])
        page.canvas.tell(model.Fact("22 of 22 connections routed."))  # (also straight after a refusal, and through the signal)
        self.assertEqual((page.words.text(), colour()), ("22 of 22 connections routed.", ["#c3cad4"]))
        page.canvas.tell("3 connections still to be routed.")
        self.assertEqual(colour(), ["#ffb74d"])
        page._hint_back()
        self.assertEqual(colour(), ["#c3cad4"])


class Finding(unittest.TestCase):
    def test_pick(self):
        s = scene()
        self.assertEqual(s.pick(5 * MM, 0, 100_000), ["sq", "w1"])  # the upper layer first, then what lies under it
        self.assertEqual(s.pick(2 * MM, 0, 100_000), ["w1"])
        self.assertEqual(s.pick(2 * MM, 300_000, 150_000), [])  # 0.3 mm beside a 0.2 mm wire: 0.2 away
        self.assertEqual(s.pick(2 * MM, 300_000, 210_000), ["w1"])
        self.assertEqual(s.pick(25 * MM, 5 * MM, 100_000), ["t", "sym"])  # the text itself before the inside of the symbol
        self.assertEqual(s.pick(22 * MM, 2 * MM, 100_000), ["sym"])
        self.assertEqual(s.pick(15 * MM, 15 * MM, 500_000), [])  # an item without a key is only looked at
        s.show_layer("high", False)
        self.assertEqual(s.pick(5 * MM, 0, 100_000), ["w1"])

    def test_windows(self):
        s = scene()
        around_w1 = (-MM, -2 * MM, 11 * MM, 2 * MM)
        self.assertEqual(sorted(s.inside(around_w1)), ["sq", "w1"])
        self.assertEqual(sorted(s.inside((-MM, -2 * MM, 5 * MM, 6 * MM), crossing=True)), ["sq", "w1", "w2"])
        self.assertEqual(s.inside((-MM, -2 * MM, 5 * MM, 6 * MM)), [])
        # a crossing window in the bend of w2 touches its box, not its line
        self.assertEqual(s.inside((2 * MM, 7 * MM, 8 * MM, 9 * MM), crossing=True), [])
        self.assertEqual(s.inside((21 * MM, MM, 22 * MM, 2 * MM), crossing=True), [])  # inside the outline, on no line

    def test_against_brute_force(self):
        """The grid that finds neighbours gives what looking at every item gives."""
        rnd = random.Random(5)
        items = []
        for n in range(3000):
            x, y = rnd.randrange(0, 100 * MM), rnd.randrange(0, 80 * MM)
            chain = [(x, y), (x + rnd.randrange(-8, 9) * MM, y + rnd.randrange(-8, 9) * MM)]
            items.append(d.Item(n, "low", [("line", chain, 150_000, None)]))
        s = d.Scene([d.Layer("low", "wire")], items)
        for _ in range(200):
            x, y = rnd.randrange(0, 100 * MM), rnd.randrange(0, 80 * MM)
            want = {i.key for i in items if d.distance(i.prims[0], x, y) <= 300_000}
            self.assertEqual(set(s.pick(x, y, 300_000)), want)

    def test_replace(self):
        s = scene()
        s.replace({"sq"}, [d.Item("new", "high", [("disc", 5 * MM, 0, MM, None)])])
        self.assertEqual(s.pick(5 * MM, 0, 1000), ["new", "w1"])
        self.assertFalse(s.has("sq"))

    def test_distances(self):
        far = d.distance
        self.assertEqual(far(("disc", 0, 0, 5, None), 3, 4), 0)
        self.assertEqual(far(("disc", 0, 0, 5, None), 6, 8), 5)
        self.assertEqual(far(("ring", 0, 0, 5, 2, None), 0, 0), 4)
        hole = ("area", [box(0, 0, 100, 100), box(40, 40, 20, 20)], None)
        self.assertEqual(far(hole, 10, 10), 0)
        self.assertEqual(far(hole, 50, 45), 5)
        self.assertEqual(far(hole, 110, 50), 10)

    def test_text_turned(self):
        """90 degrees is counter-clockwise on the screen: the text goes up from its place."""
        prim = ("text", 0, 0, "ABCD", MM, None, 90, "left", "bottom")
        x1, y1, x2, y2 = d.box_of(prim)
        self.assertLess(y1, -3 * MM)
        self.assertLessEqual(y2, 0)
        self.assertLessEqual(x2, 0)


class Looking(unittest.TestCase):
    def test_view(self):
        v = d.View.around((0, 0, 100 * MM, 50 * MM), 1000, 600, 0)
        self.assertAlmostEqual(v.scale, 1e-5)
        self.assertEqual(tuple(round(n) for n in v.to_px(50 * MM, 25 * MM)), (500, 300))
        z = v.zoomed(200, 100, 2)
        for a, b in zip(v.to_nm(200, 100), z.to_nm(200, 100)):
            self.assertAlmostEqual(a, b, delta=2)
        self.assertEqual(tuple(round(n) for n in v.panned(30, -10).to_px(50 * MM, 25 * MM)), (530, 290))

    def test_painted(self):
        for look in ("dark", "light"):
            image = d.render(scene(), 600, 400, look=look)
            palette = d.Palette(look)
            view = d.View.around(scene().bounds(), 600, 400)
            px, py = view.to_px(4.5 * MM, -0.5 * MM)  # the square
            self.assertEqual(image.pixelColor(int(px), int(py)).name(), palette.hex("symbol"))
            self.assertEqual(image.pixelColor(1, 1).name(), palette.hex("paper"))

    def test_picture_follows(self):
        """A picture that was pushed along is the one painted anew (but for the smoothed edges)."""
        one = canvas()
        one.zoom(3)
        one._paint_picture()
        one.pan(-17, 23)
        self.assertTrue(one._shift_picture())
        moved = one._picture[0]
        one._paint_picture()
        fresh = one._picture[0]
        other = sum(
            max(abs(a - b) for a, b in zip(moved.pixelColor(x, y).getRgb(), fresh.pixelColor(x, y).getRgb())) > 40
            for x in range(0, 800, 2)
            for y in range(0, 600, 2)
        )
        self.assertLess(other, 60)

    def test_the_grid_shows_on_a_board_and_under_the_rest(self):
        def spots(*layers):
            made = c.Canvas(d.Scene([d.Layer(name, name, ground=name == "board") for name in layers],
                                    [d.Item(None, name, [("area", [box(0, 0, 40 * MM, 30 * MM)], None)]) for name in layers]), look="dark")
            image = made.render_image(400, 300, box=(5 * MM, 5 * MM, 35 * MM, 25 * MM))
            return len({image.pixel(x, y) for x in range(0, 400) for y in range(0, 300)})

        self.assertGreater(spots("board"), 1)
        self.assertEqual(spots("board", "wire"), 1)

    def test_grid(self):
        grid = d.Grid(2_540_000, 1_270_000)
        self.assertEqual(grid.put(1_300_000, -1_200_000), (2_540_000, 0))
        self.assertEqual(grid.put(1_300_000, -1_200_000, fine=True), (1_270_000, -1_270_000))
        self.assertEqual(d.Grid(100, origin=(30, 0)).put(75, 49), (30, 0))
        self.assertEqual(d.Grid(1000, snap=False).put(75.4, 49.6), (75, 50))

    def test_lengths(self):
        self.assertEqual(c.length_text(2_540_000, "inch"), "0.1 in")
        self.assertEqual(c.read_length("50 mil"), 1_270_000)
        self.assertEqual(c.read_length("0,5"), 500_000)
        self.assertEqual(c.read_length("0.1", "inch"), 2_540_000)
        self.assertRaises(ValueError, c.read_length, "wide")


class Choosing(unittest.TestCase):
    def setUp(self):
        self.canvas = canvas()
        self.told = []
        self.canvas.chosen.connect(self.told.append)

    def test_click_and_cycle(self):
        one = self.canvas
        one.click(5 * MM, 0)
        self.assertEqual(one.selection, ["sq"])
        one.click(5 * MM, 0)
        self.assertEqual(one.selection, ["w1"])  # the same spot again: what lies under it
        one.click(5 * MM, 0)
        self.assertEqual(one.selection, ["sq"])
        one.click(-5 * MM, -5 * MM)
        self.assertEqual(one.selection, [])
        self.assertEqual(self.told, [["sq"], ["w1"], ["sq"], []])

    def test_add_and_take_away(self):
        one = self.canvas
        one.click(2 * MM, 0)
        one.click(2 * MM, 5 * MM, {"ctrl"})
        self.assertEqual(one.selection, ["w1", "w2"])
        one.click(2 * MM, 0, {"ctrl"})
        self.assertEqual(one.selection, ["w2"])
        one.click(-5 * MM, -5 * MM, {"ctrl"})
        self.assertEqual(one.selection, ["w2"])
        one.key("Esc")
        self.assertEqual(one.selection, [])

    def test_windows(self):
        one = self.canvas
        one.drag(-MM, -3 * MM, 12 * MM, 3 * MM)
        self.assertEqual(sorted(one.selection), ["sq", "w1"])
        one.drag(11 * MM, 9 * MM, 9 * MM, 8 * MM)  # right to left: touched
        self.assertEqual(one.selection, ["w2"])
        one.drag(9 * MM, 8 * MM, 11 * MM, 9 * MM)
        self.assertEqual(one.selection, [])

    def test_gone_after_an_edit(self):
        one = self.canvas
        one.choose(["w1", "sq"])
        one.scene.replace({"sq"}, [])
        one.changed()
        self.assertEqual(one.selection, ["w1"])

    def test_filter(self):
        self.canvas.may_pick = lambda key: key != "sq"
        self.canvas.click(5 * MM, 0)
        self.assertEqual(self.canvas.selection, ["w1"])


class Watcher(c.Tool):
    name, hint, keys = "Watch", "Click", ("Space",)

    def __init__(self, on):
        super().__init__(on)
        self.did, self.half = [], False

    def press(self, x, y, mods=frozenset()):
        self.did.append(("press", self.snap(x, y, mods)))
        self.half = True

    def release(self, x, y, mods=frozenset()):
        self.did.append(("release", self.snap(x, y, mods)))

    def key(self, name, mods=frozenset()):
        self.did.append(name)
        return name == "Space"

    def right(self, x, y, mods=frozenset()):
        self.did.append("right")
        return True

    def cancel(self):
        half, self.half = self.half, False
        return half

    def stop(self):
        self.did.append("stop")


class Tools(unittest.TestCase):
    def test_a_tool(self):
        one = canvas()
        tool = one.start(Watcher(one))
        one.press(1_300_000, 0)
        one.release(1_300_000, 0, {"alt"})
        self.assertTrue(one.key("Space"))
        self.assertTrue(one.right_click(0, 0))
        self.assertEqual(tool.did, [("press", (2_540_000, 0)), ("release", (1_270_000, 0)), "Space", "right"])
        one.key("Esc")  # what is half done
        self.assertIs(one.tool, tool)
        one.key("Esc")  # the tool
        self.assertIs(one.tool, one.idle)
        self.assertEqual(tool.did[-1], "stop")

    def test_a_drag_over_the_selection(self):
        one, asked = canvas(), []

        def drag_tool(keys, x, y):
            asked.append(keys)
            return Watcher(one)

        one.drag_tool = drag_tool
        one.drag(2 * MM, 0, 6 * MM, 4 * MM)
        self.assertEqual(asked, [["w1"]])
        self.assertEqual(one.selection, ["w1"])

    def test_mouse(self):
        """Qt's own events reach the same places."""
        one = canvas()

        def send(kind, x, y, button, buttons):
            place = QtCore.QPointF(*one.view.to_px(x, y))
            event = QtGui.QMouseEvent(kind, place, place, button, buttons, QtCore.Qt.NoModifier)
            QtWidgets.QApplication.sendEvent(one, event)

        left, none, middle = QtCore.Qt.LeftButton, QtCore.Qt.NoButton, QtCore.Qt.MiddleButton
        kinds = QtCore.QEvent
        send(kinds.MouseMove, 2 * MM, 0, none, none)
        self.assertEqual(one.under, "w1")
        send(kinds.MouseButtonPress, 2 * MM, 0, left, left)
        send(kinds.MouseButtonRelease, 2 * MM, 0, left, none)
        self.assertEqual(one.selection, ["w1"])
        before = one.view.copy()
        send(kinds.MouseButtonPress, 2 * MM, 0, middle, middle)
        send(kinds.MouseMove, 6 * MM, 0, none, middle)
        send(kinds.MouseButtonRelease, 6 * MM, 0, middle, none)
        self.assertNotEqual(before.x0, one.view.x0)
        self.assertEqual(before.scale, one.view.scale)
        place = QtCore.QPointF(400, 300)
        under = one.view.to_nm(400, 300)
        wheel = QtGui.QWheelEvent(
            place, place, QtCore.QPoint(), QtCore.QPoint(0, 120), none, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False
        )
        QtWidgets.QApplication.sendEvent(one, wheel)
        self.assertGreater(one.view.scale, before.scale)
        for a, b in zip(under, one.view.to_nm(400, 300)):
            self.assertAlmostEqual(a, b, delta=5)

    def test_typing_in_place(self):
        one, taken = canvas(), []

        def take(text):
            if text == "bad":
                return "Not this"
            taken.append(text)

        made = one.ask(0, 0, "bad", take)
        made.take()
        self.assertIs(one.box, made)
        made.setText("good")
        made.take()
        self.assertEqual((taken, one.box), (["good"], None))
        one.ask(0, 0, "x", take)
        one.key("Esc")
        self.assertEqual((taken, one.box), (["good"], None))

    def test_fingers(self):
        """A tap clicks, two fingers apart zoom, one finger moves the picture."""
        one = canvas()
        tracker = one._fingers
        at = one.view.to_px(2 * MM, 0)
        one._finger_does(tracker.begin(0, {1: at}) + tracker.end(0.1, {}))
        self.assertEqual(one.selection, ["w1"])
        before = one.view.copy()
        one._finger_does(tracker.begin(1, {1: (100, 100)}) + tracker.update(1.1, {1: (160, 100)}) + tracker.end(1.2, {}))
        self.assertAlmostEqual((before.x0 - one.view.x0) * before.scale, 60, delta=0.1)
        does = tracker.begin(2, {1: (300, 300), 2: (500, 300)}) + tracker.update(2.1, {1: (200, 300), 2: (600, 300)})
        one._finger_does(does)
        self.assertGreater(one.view.scale, before.scale * 1.7)

    def test_page(self):
        one = canvas()
        page = c.EditorPage(one, y_up=True)
        one.move(2_540_000, 5_080_000)
        self.assertEqual(page.place.text(), "X 2.54   Y -5.08 mm")
        page.set_grid(1_270_000)
        self.assertEqual((one.grid.step, page.grid_button.text()), (1_270_000, "Grid: 50 mil"))
        entries = one.menu_entries(2 * MM, 0)
        self.assertEqual(entries[-1][0], "Zoom to Fit\tF6")
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
