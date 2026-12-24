# SPDX-License-Identifier: LGPL-2.1-or-later
"""The board editor (electronics_pcb_editor.py, its tools and panels) without a screen: Qt's "offscreen" platform, no
FreeCAD window. Run with FreeCAD's own Python by unit/test_ecad_canvas_qt.py."""

import contextlib
import os
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from fission180.compat import QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from fission180 import electronics_pcb_dialogs as dialogs  # noqa: E402
from fission180 import electronics_pcb_editor as ed  # noqa: E402
from fission180 import electronics_pcb_tools as tools  # noqa: E402
from fission180.ecad import board_ops, drc, model, parts, store  # noqa: E402

MM = 1_000_000


class Hold:
    """The design in memory, with undo steps as the document has them."""

    unit = "mm"

    def __init__(self, design):
        self.now, self.steps, self.names, self.said = design, [], [], []

    def design(self):
        return self.now

    @contextlib.contextmanager
    def edit(self, name, sections=None):
        before = store.dump(self.now)
        try:
            yield self.now
        except BaseException:
            self.now = store.load(before)
            raise
        after = store.dump(self.now)
        changed = [key for key in after if after[key] != before[key]]
        if sections is not None and not set(changed) <= set(sections):
            raise AssertionError("%s changed %s, but said only %s" % (name, changed, sections))
        if changed:
            self.steps.append(before)
            self.names.append(name)

    def undo(self, editor):
        self.now = store.load(self.steps.pop())
        self.names.pop()
        editor.reload()
        APP.processEvents()

    def say_chosen(self, parts_, nets):
        self.said.append((tuple(parts_), tuple(nets)))


def lamp():
    """A connector, a resistor and an LED on a 40 x 30 mm board: nets VCC, LED, GND."""
    design = model.new_design("Lamp")
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 40 * MM, 30 * MM))
    board_ops.place_footprint(design, parts.footprint("LED_0805"), 30 * MM, 10 * MM, reference="D1", value="red", nets={"1": "GND", "2": "LED"})
    board_ops.place_footprint(design, parts.footprint("R_0805"), 20 * MM, 10 * MM, reference="R1", value="330", nets={"1": "VCC", "2": "LED"})
    names = [name for name in ("PinHeader_1x02_P2.54mm_Vertical", "PinHeader_1x02_P2.54mm") if parts.footprint(name)]
    board_ops.place_footprint(design, parts.footprint(names[0]) if names else header(), 6 * MM, 10 * MM, reference="J1", value="5V",
                              nets={"1": "VCC", "2": "GND"})
    return design


def header():
    pads = [model.Pad(str(n + 1), "thru", "rect" if n == 0 else "circle", 0, n * 2_540_000, width=1_700_000, height=1_700_000, drill=MM,
                      layers=["*.Cu", "*.Mask"]) for n in range(2)]
    return model.Footprint("Header", pads=pads, kind="through_hole", fields=[
        model.Field("Reference", "J?", 0, -2_500_000, layer="F.SilkS"), model.Field("Value", "", 0, 5 * MM, layer="F.Fab")])


class Board(unittest.TestCase):
    def setUp(self):
        self.hold = Hold(lamp())
        self.page = ed.BoardEditor(self.hold, look="dark")
        self.page.resize(1200, 800)
        self.page.canvas.resize(880, 760)
        self.page.canvas.fit()
        self.canvas = self.page.canvas
        self.said = []
        self.canvas.told.connect(self.said.append)
        self.addCleanup(self.page.deleteLater)

    def part(self, name):
        return board_ops.footprint(self.hold.now, name)

    def pad(self, name, number):
        fp = self.part(name)
        from fission180.ecad import place

        pad = next(one for one in fp.pads if one.number == number)
        return place.apply(place.footprint_matrix(fp), pad.x, pad.y)

    def route(self, a, b, *between):
        self.page.start_route()
        self.canvas.click(*self.pad(*a))
        for spot in between:
            self.canvas.click(*spot)
        self.canvas.click(*self.pad(*b))

    def test_it_shows_the_board(self):
        self.assertEqual(self.page.open_count, 3)
        self.assertEqual(self.page.count.text(), "3 unrouted")
        image = self.canvas.render_image(fit=True)
        self.assertGreater(image.width(), 100)
        self.assertEqual(self.canvas.pick(*self.pad("R1", "1"))[0], self.part("R1").uid)

    def test_drag_a_part_and_undo(self):
        r1 = self.part("R1")
        self.canvas.press(20 * MM, 10 * MM)
        self.canvas.move(22 * MM, 12 * MM)
        self.canvas.move(24 * MM, 15 * MM)
        tool = self.canvas.tool
        self.assertIsInstance(tool, tools.MoveTool)
        self.assertEqual((r1.x, r1.y), (20 * MM, 10 * MM))  # the design itself is not touched yet
        wires = [w for w in self.page.live.wires.airwires() if w[0] == "LED"]
        self.assertTrue(any(abs(p[1] - 15 * MM) < MM for w in wires for p in w[1:3]))  # the airwire is where the part is
        self.canvas.release(24 * MM, 15 * MM)
        self.assertEqual((self.part("R1").x, self.part("R1").y), (24 * MM, 15 * MM))
        self.assertEqual(self.hold.names, ["Move"])
        self.assertIs(self.canvas.tool, self.canvas.idle)
        self.hold.undo(self.page)
        self.assertEqual((self.part("R1").x, self.part("R1").y), (20 * MM, 10 * MM))
        self.assertEqual(self.canvas.pick(20 * MM, 10 * MM)[0], self.part("R1").uid)

    def test_escape_puts_it_back(self):
        self.canvas.choose([self.part("R1").uid])
        self.canvas.move(20 * MM, 10 * MM)
        self.page.start_move()
        self.canvas.move(10 * MM, 25 * MM)
        self.canvas.right_click(10 * MM, 25 * MM)
        self.assertEqual(self.canvas.tool.draft.design.board.footprints[1].angle, 90)
        self.canvas.key("Esc")
        self.assertEqual((self.part("R1").x, self.part("R1").angle), (20 * MM, 0))
        self.assertEqual(self.hold.names, [])
        self.assertEqual(self.canvas.lifted, frozenset())
        a = sorted(tuple(sorted(w[1:3])) for w in self.page.live.wires.airwires())
        from fission180.ecad import connect

        self.assertEqual(a, sorted(tuple(sorted(w[1:3])) for w in connect.Connections(self.hold.now.board).airwires()))

    def test_move_turn_and_turn_over(self):
        self.page.start_move()
        self.canvas.click(20 * MM, 10 * MM)
        self.canvas.move(20 * MM, 20 * MM)
        self.canvas.right_click(20 * MM, 20 * MM)
        self.assertTrue(self.canvas.tool.middle(20 * MM, 20 * MM))
        self.canvas.click(20 * MM, 20 * MM)
        r1 = self.part("R1")
        self.assertEqual((r1.x, r1.y, r1.side), (20 * MM, 20 * MM, "back"))
        self.assertEqual(r1.angle % 180, 90)
        self.assertEqual(self.hold.names, ["Move"])  # one step for all of it
        self.assertIsInstance(self.canvas.tool, tools.MoveTool)  # and on with the next one

    def test_route_a_trace(self):
        self.route(("R1", "2"), ("D1", "2"))
        self.assertEqual(self.hold.names, ["Route LED"])
        self.assertEqual(self.page.open_count, 2)
        self.assertTrue(all(one.net == "LED" for one in self.hold.now.board.tracks))
        self.assertIn("still to be routed", self.canvas.tool.hint)
        found = [one for one in drc.check(self.hold.now) if one.severity == "error" and one.rule != "unconnected_items"]
        self.assertEqual(found, [])

    def test_route_with_a_via(self):
        self.page.start_route()
        self.canvas.click(*self.pad("J1", "1"))
        self.canvas.click(12 * MM, 20 * MM)
        self.canvas.move(16 * MM, 20 * MM)
        self.canvas.key("Space")
        self.assertEqual(self.page.look.active, "B.Cu")
        self.canvas.move(16 * MM, 26 * MM)
        self.canvas.key("Enter")
        board = self.hold.now.board
        self.assertEqual([(one.x, one.y, one.net) for one in board.vias], [(16 * MM, 20 * MM, "VCC")])
        self.assertEqual({one.layer for one in board.tracks}, {"F.Cu", "B.Cu"})
        self.assertEqual(self.hold.names, ["Route VCC"])
        self.hold.undo(self.page)
        self.assertEqual((self.hold.now.board.tracks, self.hold.now.board.vias), ([], []))
        self.assertEqual(self.page.open_count, 3)

    def test_route_from_an_airwire_and_width(self):
        self.page.start_route()
        (x1, y1), (x2, y2) = next(w[1:3] for w in self.page.live.wires.airwires() if w[0] == "LED")
        self.canvas.click((x1 * 2 + x2) // 3, (y1 * 2 + y2) // 3)
        tool = self.canvas.tool
        self.assertTrue(tool.busy)
        self.assertEqual(tool.router.at, (x1, y1))
        self.canvas.move(25 * MM, 5 * MM)
        self.canvas.key("0")
        self.canvas.box.setText("0.5")
        self.canvas.box.take()
        self.assertEqual(tool.router.width, 500_000)
        self.canvas.key("Backspace")
        self.canvas.key("Esc")
        self.assertEqual(self.hold.names, [])

    def test_ripup_and_delete(self):
        self.route(("R1", "2"), ("D1", "2"))
        self.canvas.key("Esc")
        track = self.hold.now.board.tracks[0]
        self.canvas.choose([track.uid])
        self.assertEqual(self.page.net, "LED")
        self.assertEqual(self.hold.said[-1], ((), ("LED",)))
        self.canvas.key("Del")
        self.assertNotIn(track.uid, [one.uid for one in self.hold.now.board.tracks])
        self.assertEqual(self.hold.names[-1], "Ripup")
        self.canvas.choose([self.part("R1").uid])
        self.canvas.key("Del")  # (not in a schematic here: it may go)
        self.assertNotIn("R1", [one.reference for one in self.hold.now.board.footprints])

    def test_a_bad_place_is_marked(self):
        self.canvas.drag(20 * MM, 10 * MM, 30 * MM, 10 * MM)
        self.assertTrue(any(one.rule in ("shorting_items", "clearance", "courtyards_overlap") for one in self.page.marks))
        self.assertTrue(self.said)
        self.assertTrue(self.page.check())
        self.assertGreater(self.page.errors.list.topLevelItemCount(), 0)
        one = next(one for one in self.page.found if one.severity == "error")
        self.page.go_to_finding(one)
        self.page.accept(one)
        self.assertNotIn(one.key(), [other.key() for other in self.page.found])
        self.assertIn(one.key(), [other.key() for other in self.page.found.accepted])
        if one.value is not None:
            self.assertEqual(self.hold.now.rules.measured, {one.key(): one.value})
        self.hold.now.rules.measured.clear()  # (accepted by an older version)
        self.page.check()
        self.assertEqual(self.page.remembered, one.value is not None)
        self.page.accept(one, False)
        self.assertIn(one.key(), [other.key() for other in self.page.found])

    def test_the_inspector(self):
        r1 = self.part("R1")
        self.canvas.choose([r1.uid])
        inspector = self.page.inspector
        self.assertEqual(inspector.box("Value").text(), "330")
        self.assertEqual(inspector.box("X").text(), "20 mm")
        self.assertEqual(inspector.box("Y").text(), "-10 mm")
        inspector.type_into("X", "0.5 in")
        self.assertEqual(self.part("R1").x, 12_700_000)
        inspector.type_into("Angle", "45")
        self.assertEqual(self.part("R1").angle, 45)
        inspector.type_into("X", "nonsense")
        self.assertEqual(self.part("R1").x, 12_700_000)
        inspector.box("Side").setCurrentIndex(1)
        inspector.box("Side").activated.emit(1)
        self.assertEqual(self.part("R1").side, "back")
        self.assertEqual(len(self.hold.names), 3)

    def test_outline_pour_and_drawings(self):
        self.page.start_outline("rectangle")
        self.canvas.click(-5 * MM, -5 * MM)
        self.canvas.move(MM, MM)
        self.canvas.key("5")
        self.canvas.box.setText("50 x 40")
        self.canvas.box.take()
        self.assertEqual(board_ops.outline_box(self.hold.now)[2:], (45 * MM + 25_000, 35 * MM + 25_000))
        self.page.start_pour({"net": "GND", "layers": ["B.Cu"]})
        for x, y in ((0, 0), (30, 0), (30, 20), (0, 20)):
            self.canvas.click(x * MM, y * MM)
        self.canvas.key("Enter")
        zone = self.hold.now.board.zones[0]
        self.assertEqual((zone.net, zone.layers, len(zone.outline[0][0])), ("GND", ["B.Cu"], 4))
        self.canvas.key("Esc")
        self.page.start_drawing("circle")
        self.canvas.click(10 * MM, 25 * MM)
        self.canvas.click(12 * MM, 25 * MM)
        self.assertEqual(self.hold.now.board.graphics[-1].kind, "circle")
        self.page.start_text()
        self.canvas.click(5 * MM, 28 * MM)
        self.canvas.box.setText("Lamp 1")
        self.canvas.box.take()
        self.assertEqual(self.hold.now.board.graphics[-1].text, "Lamp 1")
        self.page.start_hole()
        self.canvas.click(3 * MM, 3 * MM)
        self.assertEqual(self.hold.now.board.footprints[-1].pads[0].drill, 3_200_000)

    def test_from_below(self):
        x, y = self.pad("R1", "1")
        before = self.canvas.view.to_px(x, y)
        self.page.turn_over()
        after = self.canvas.view.to_px(x, y)
        self.assertAlmostEqual(before[0] + after[0], self.canvas.width(), delta=1)  # mirrored about the middle
        self.assertAlmostEqual(before[1], after[1], delta=0.01)
        self.assertEqual(self.page.look.active, "B.Cu")
        self.assertEqual(self.canvas.pick(x, y)[0], self.part("R1").uid)
        self.canvas.fit()
        self.assertTrue(self.canvas.view.flip)

    def test_layers_and_filter(self):
        layers = self.page.layers
        see = layers.rows["F.SilkS"][0]
        see.setChecked(False)
        self.assertIn("F.SilkS", self.page.look.hidden)
        self.assertFalse(self.page.picture.scene.layer("F.SilkS").visible)
        self.page.set_filter("footprint", False)
        self.page.set_filter("field", False)
        self.assertEqual(self.canvas.pick(*self.pad("R1", "1")), [])
        self.page.set_active("B.Cu")
        self.assertEqual([one.name for one in self.page.picture.scene.layers if one.name.endswith(".Cu")][-1], "B.Cu")

    def test_via_copy_and_measure(self):
        self.page.start_via()
        self.canvas.click(15 * MM, 25 * MM)
        via = self.hold.now.board.vias[0]
        self.assertEqual((via.x, via.y, via.net), (15 * MM, 25 * MM, ""))
        self.canvas.key("Esc")
        self.canvas.choose([via.uid])
        self.assertTrue(self.page.copy_chosen())
        self.page.paste()
        self.canvas.move(18 * MM, 25 * MM)
        self.canvas.click(18 * MM, 25 * MM)
        self.assertEqual(sorted(one.x for one in self.hold.now.board.vias), [15 * MM, 18 * MM])
        self.assertIs(self.canvas.tool, self.canvas.idle)
        tool = self.page.start_measure()
        self.canvas.click(15.1 * MM, 25.1 * MM)
        self.canvas.click(18.1 * MM, 24.9 * MM)
        self.assertEqual((tool.first, tool.second), ((15 * MM, 25 * MM), (18 * MM, 25 * MM)))
        self.assertIn("3 mm", tool.hint)

    def test_the_menu(self):
        self.canvas.choose([self.part("R1").uid])
        texts = [entry[0].split("\t")[0] for entry in self.canvas.menu_entries(20 * MM, 10 * MM) if entry]
        for text in ("Move", "Rotate 90\u00b0", "Turn Over to the Other Side", "Lock", "Delete"):
            self.assertIn(text, texts)

    def test_a_schematic_part_stays(self):
        r1 = self.part("R1")
        sheet = next(iter(self.hold.now.schematic.sheets.values()))
        symbol = model.SheetSymbol("Fission180:R", fields=[model.Field("Reference", "R1"), model.Field("Value", "330")])
        sheet.symbols.append(symbol)
        r1.path = "/%s" % symbol.uid
        self.page.read()
        self.canvas.choose([r1.uid])
        self.canvas.key("Del")
        self.assertIsNotNone(self.part("R1"))
        self.assertIn("schematic", self.said[-1])

    def test_the_rules_window(self):
        window = dialogs.RulesWindow(self.page)
        box = window.values["track"][0]
        box.setText("0.2")
        window.new_class("Power")
        row = window.classes.rowCount() - 1
        window.classes.item(row, 2).setText("0.8 mm")
        nets = {window.nets.item(n, 0).text(): window.nets.cellWidget(n, 1) for n in range(window.nets.rowCount())}
        nets["VCC"].setCurrentText("Power")
        window._take()
        rules = self.hold.now.rules
        self.assertEqual(rules.track, 200_000)
        self.assertEqual(self.page.nets.width("VCC"), 800_000)
        self.assertNotEqual(self.page.nets.width("GND"), 800_000)
        self.assertEqual(self.hold.names, ["Design Rules"])
        window = dialogs.RulesWindow(self.page, 1)  # renamed, and the net goes along
        window.classes.item(1, 0).setText("Supply")
        window._take()
        self.assertEqual([one.name for one in self.hold.now.rules.classes][1:], ["Supply"])
        self.assertEqual(self.page.nets.width("VCC"), 800_000)
        window = dialogs.RulesWindow(self.page, 1)
        window.classes.item(1, 2).setText("wide")
        window._take()
        self.assertIn("Supply", window.wrong.text())
        window.classes.setCurrentCell(1, 0)
        window.remove_class()
        window._take()
        self.assertEqual(len(self.hold.now.rules.classes), 1)
        self.assertNotEqual(self.page.nets.width("VCC"), 800_000)

    def test_the_layer_stack(self):
        window = dialogs.StackWindow(self.page)
        self.assertEqual(window.total.text(), "1.6 mm")
        window.count.setCurrentIndex(window.count.findData(4))
        window._other_count()
        window._take()
        board = self.hold.now.board
        self.assertEqual(board.copper, ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
        self.assertEqual(self.page.on_layer.count(), 4)
        self.assertIn("In1.Cu", self.page.layers.rows)
        self.page.start_route()
        self.canvas.click(*self.pad("J1", "1"))
        self.canvas.move(12 * MM, 20 * MM)
        self.canvas.key("Space")
        self.assertEqual(self.page.look.active, "In1.Cu")
        self.canvas.key("Esc")
        self.canvas.key("Esc")

    def test_the_pour_window(self):
        window = dialogs.pour_form(self.page)
        names = [row.label for row in window.rows()]
        self.assertEqual(names[:3], ["Signal", "Top", "Bottom"])
        self.assertEqual(window.box.box("Signal").currentText(), "GND")
        window._take()
        window.then()
        for x, y in ((1, 1), (39, 1), (39, 29), (1, 29)):
            self.canvas.click(x * MM, y * MM)
        self.canvas.key("Enter")
        zone = self.hold.now.board.zones[0]
        self.assertEqual((zone.net, zone.layers), ("GND", ["F.Cu"]))
        window = dialogs.pour_form(self.page, zone)
        window.box.type_into("Isolate", "0.4")
        window._take()
        self.assertEqual(self.hold.now.board.zones[0].clearance, 400_000)
        window = dialogs.pour_form(self.page, from_outline=True)
        window._take()
        self.assertEqual(len(self.hold.now.board.zones), 2)
        window = dialogs.keepout_form(self.page)
        window._take()
        window.then()
        self.canvas.key("Esc")

    def test_the_array_window(self):
        self.page.start_via()
        self.canvas.click(15 * MM, 25 * MM)
        self.canvas.key("Esc")
        window = dialogs.array_form(self.page, [self.hold.now.board.vias[0].uid])
        window.box.type_into("Columns", "3")
        window.box.type_into("Distance across", "2")
        window._take()
        self.assertEqual(sorted(one.x for one in self.hold.now.board.vias), [15 * MM, 17 * MM, 19 * MM])

    def test_update_from_the_schematic(self):
        from fission180.ecad import sync
        from Fission180Tests import ecad_lamp

        self.hold.now = ecad_lamp.schematic() if hasattr(ecad_lamp, "schematic") else self.hold.now
        self.page.read()
        changes = sync.board_from_schematic(self.hold.now)
        if not changes:
            self.skipTest("the lamp has no schematic here")
        window = dialogs.UpdateWindow(self.page, changes)
        self.assertGreater(window.list.topLevelItemCount(), 0)
        window._take()
        self.assertEqual(self.hold.names, ["Update from Schematic"])
        self.assertFalse(sync.board_from_schematic(self.hold.now))
        self.assertGreater(self.page.open_count, 0)

    def test_more_tools(self):
        self.canvas.choose([self.part("R1").uid, self.part("D1").uid])
        self.page.align("top")
        self.page.lock_chosen_or_not()
        self.assertTrue(self.part("R1").locked)
        self.page.lock_chosen_or_not()
        self.assertFalse(self.part("R1").locked)
        self.route(("R1", "2"), ("D1", "2"))
        self.canvas.key("Esc")
        track = max(self.hold.now.board.tracks, key=board_ops.track_length)
        count = len(self.hold.now.board.tracks)
        self.page.start_split()
        self.canvas.click((track.x1 + track.x2) // 2, (track.y1 + track.y2) // 2)
        self.assertEqual(len(self.hold.now.board.tracks), count + 1)
        self.page.start_ripup("net")
        self.canvas.click((track.x1 + track.x2) // 2, (track.y1 + track.y2) // 2)
        self.assertEqual(self.hold.now.board.tracks, [])
        self.page.start_drawing("arc")
        for x, y in ((5, 25), (7, 23), (9, 25)):
            self.canvas.click(x * MM, y * MM)
        self.assertEqual(self.hold.now.board.graphics[-1].kind, "arc")
        self.canvas.key("Esc")
        self.page.show_by_name()
        self.canvas.box.setText("led")
        self.canvas.box.take()
        self.assertEqual(self.page.net, "LED")
        self.canvas.key("Esc")
        self.assertEqual(self.page.net, "")

    def test_a_locked_part_shows_it(self):
        uid = self.hold.now.board.footprints[0].uid

        def shown():
            return [prim for item in self.page.picture.items_of("footprint", self.hold.now.board.footprints[0]) if item.layer == "parts" for prim in item.prims]

        self.assertFalse(shown())
        self.canvas.choose([uid])
        self.page.lock_chosen(True)
        self.assertTrue(shown())
        self.page.lock_chosen(False)
        self.assertFalse(shown())

    def test_corners_joints_and_fanout(self):
        design = self.hold.now
        board_ops.add_track(design, [(3 * MM, 3 * MM), (6 * MM, 3 * MM), (9 * MM, 3 * MM), (9 * MM, 8 * MM)], "F.Cu", net="GND")
        self.page.read()
        self.page.optimize()
        self.assertEqual(len(self.hold.now.board.tracks), 2)
        long = next(t for t in self.hold.now.board.tracks if t.y1 == t.y2)
        shown = self.page.picture.scene.box([long.uid])
        self.assertGreaterEqual(shown[2] - shown[0], 6 * MM)  # (the picture has the whole of it, not its first piece)
        self.page.optimize()
        self.assertEqual(self.hold.names, ["Optimize"])
        self.page.start_miter()
        self.assertEqual([row.label for row in self.canvas.tool.options()], ["Corner", "Size"])
        self.canvas.click(9.1 * MM, 2.9 * MM)
        self.assertEqual(self.hold.names, ["Optimize", "Miter"])
        self.assertIn((8 * MM, 3 * MM, 9 * MM, 4 * MM), [(t.x1, t.y1, t.x2, t.y2) for t in self.hold.now.board.tracks])
        self.canvas.key("Esc")

    def test_what_the_live_check_said_goes_with_its_cause(self):
        page, line = self.page, self.page.words

        def move(name, x, y):
            fp = self.part(name)
            page.edit("Move", lambda design: board_ops.move(design, [fp.uid], round(x * MM - fp.x), round(y * MM - fp.y)))

        rest = line.text()
        move("R1", 6, 10)
        self.assertIn("J1", line.text())
        self.assertTrue(page.marks)
        move("R1", 20, 20)
        self.assertEqual((line.text(), page.marks), (rest, []))
        move("R1", 6, 10)
        self.assertIn("J1", line.text())
        self.hold.undo(page)
        page._reload_now()
        self.assertEqual((line.text(), page.marks), (rest, []))

    def pairs(self):
        for name, x in (("R8", 8), ("R9", 32)):
            board_ops.place_footprint(self.hold.now, parts.footprint("R_0805"), x * MM, 22 * MM, 90, reference=name, nets={"1": "A_P", "2": "A_N"})
        self.page.read()

    def test_a_differential_pair(self):
        self.pairs()
        tool = self.page.start_bundle() or self.canvas.tool
        self.assertEqual(tool.name, "Route Differential Pair")
        self.canvas.click(*self.pad("R1", "1"))
        self.assertIn("not one of a pair", self.said[-1])
        self.canvas.click(*self.pad("R8", "1"))
        self.assertTrue(tool.busy)
        self.canvas.move(20 * MM, 24 * MM)
        tool.settle()
        self.assertIn("skew", tool.hint)
        self.assertEqual([row.label for row in tool.options()], ["Signals", "Layer", "Width", "Gap", "Length of A_P", "Length of A_N", "Skew"])
        self.page.grab()
        self.canvas.click(20 * MM, 24 * MM)
        self.canvas.click(*self.pad("R9", "2"))
        self.assertFalse(tool.busy)
        self.assertEqual(self.hold.names, ["Route Differential Pair"])
        self.assertEqual({one.net for one in self.hold.now.board.tracks}, {"A_P", "A_N"})
        self.assertFalse([w for w in self.page.live.wires.airwires() if w[0].startswith("A_")])
        self.assertEqual([n.text for n in drc.check(self.hold.now) if n.rule in ("clearance", "shorting_items", "tracks_crossing")], [])
        self.canvas.key("Esc")
        self.hold.undo(self.page)
        self.assertFalse(self.hold.now.board.tracks)

    def test_a_pair_over_vias(self):
        self.pairs()
        self.page.start_bundle()
        tool = self.canvas.tool
        self.canvas.click(*self.pad("R8", "1"))
        for x, layer in ((14, "B.Cu"), (26, "F.Cu")):
            self.canvas.move(x * MM, 22 * MM)
            tool.settle()
            self.canvas.key("Space")
            self.assertEqual((tool.bundle.layer, self.page.look.active), (layer, layer))
            self.assertIn("On ", tool.hint)
            self.page.grab()
        self.canvas.key("Backspace")
        self.assertEqual(self.page.look.active, "B.Cu")
        self.canvas.key("Ctrl+Up")
        self.assertEqual(self.page.look.active, "F.Cu")
        self.canvas.click(*self.pad("R9", "1"))
        self.assertFalse(tool.busy)
        self.assertEqual((self.hold.names, len(self.hold.now.board.vias)), (["Route Differential Pair"], 4))
        self.assertFalse([w for w in self.page.live.wires.airwires() if w[0].startswith("A_")])
        self.assertEqual([n.text for n in drc.check(self.hold.now) if n.rule in ("clearance", "shorting_items", "tracks_crossing", "hole_to_hole")], [])
        self.canvas.key("Esc")
        self.hold.undo(self.page)
        self.assertFalse(self.hold.now.board.tracks or self.hold.now.board.vias)

    def test_a_pair_whose_pads_are_swapped(self):
        self.pairs()
        fp = board_ops.footprint(self.hold.now, "R9")
        for pad in fp.pads:
            pad.net = {"A_P": "A_N", "A_N": "A_P"}[pad.net]
        x, y = 32 * MM, 22 * MM
        board_ops.add_keepout(self.hold.now, [(x + 2 * MM, y - 9 * MM), (x + 3 * MM, y - 9 * MM), (x + 3 * MM, y + 9 * MM), (x + 2 * MM, y + 9 * MM)], ["F.Cu"])
        self.page.read()
        self.page.start_bundle()
        self.canvas.click(*self.pad("R8", "1"))
        self.canvas.move(*self.pad("R9", "1"))
        self.assertTrue(self.canvas.tool.bundle.swapped)
        self.assertIn("other way round", self.canvas.tool.hint)
        with mock.patch("fission180.electronics_pcb_bundle.ProgressWindow") as window:  # (it wants FreeCAD's main window)
            window.return_value.cancelled.return_value = False
            self.canvas.click(*self.pad("R9", "1"))
        self.assertEqual(self.hold.names, ["Route Differential Pair"])
        self.assertEqual(len(self.hold.now.board.vias), 4)
        self.assertFalse([w for w in self.page.live.wires.airwires() if w[0].startswith("A_")])

    def test_a_pair_that_ends_in_the_open(self):
        self.pairs()
        self.page.start_bundle()
        self.canvas.click(*self.pad("R8", "1"))
        self.canvas.click(20 * MM, 22 * MM)
        self.canvas.key("Enter")
        self.assertEqual(self.hold.names, ["Route Differential Pair"])
        self.page.start_bundle()
        self.canvas.click(*self.pad("R9", "1"))
        self.canvas.move(20 * MM, 26 * MM)
        self.canvas.key("Esc")  # nothing was clicked: nothing stays
        self.assertEqual(self.hold.names, ["Route Differential Pair"])

    def test_route_multiple(self):
        self.pairs()
        self.page.start_bundle(True)
        tool = self.canvas.tool
        for number in ("1", "2"):
            self.canvas.click(*self.pad("R8", number))
        self.assertEqual(len(tool.gathered), 2)
        self.canvas.key("Enter")
        self.assertTrue(tool.busy)
        self.canvas.click(*self.pad("R9", "1"))
        self.assertEqual(self.hold.names, ["Route Multiple"])
        self.assertFalse([w for w in self.page.live.wires.airwires() if w[0].startswith("A_")])

    def test_a_dimension(self):
        self.page.start_dimension()
        tool = self.canvas.tool
        for spot in (self.pad("R1", "1"), self.pad("D1", "2"), (25 * MM, 4 * MM)):
            self.canvas.move(*spot)
            self.page.grab()
            self.canvas.click(*spot)
        self.assertEqual(self.hold.names, ["Dimension"])
        one = self.hold.now.board.graphics[-1]
        self.assertIn(" mm", one.extra[0])
        self.assertEqual([row.label for row in tool.options()], ["Measure", "Layer"])
        self.canvas.key("Esc")
        self.canvas.key("Esc")
        self.assertIs(self.canvas.tool, self.canvas.idle)
        self.assertEqual(self.canvas.pick(24 * MM, 4 * MM), [one.uid])
        self.canvas.press(24 * MM, 4 * MM)
        self.canvas.move(24 * MM, 3 * MM)
        self.canvas.move(24 * MM, 2 * MM)
        self.canvas.release(24 * MM, 2 * MM)
        self.assertEqual(self.hold.names, ["Dimension", "Move"])
        self.assertEqual(self.canvas.pick(24 * MM, 2 * MM), [one.uid])

    def test_slice(self):
        design = self.hold.now
        for y in (20, 22):
            board_ops.add_track(design, [(5 * MM, y * MM), (15 * MM, y * MM)], "F.Cu", net="VCC")
        self.page.read()
        tool = self.page.start_slice() or self.canvas.tool
        self.canvas.click(10 * MM, 19 * MM)
        self.canvas.click(10 * MM, 19.5 * MM)  # it crosses nothing: the first place stays
        self.assertEqual(self.hold.names, [])
        self.canvas.move(10 * MM, 23 * MM)
        self.page.grab()
        self.canvas.click(10 * MM, 23 * MM)
        self.assertEqual((self.hold.names, len(self.hold.now.board.tracks)), (["Slice"], 4))
        self.assertEqual([row.label for row in tool.options()], ["Gap"])
        tool.options()[0].apply(2 * MM)
        self.canvas.click(7 * MM, 21 * MM)
        self.canvas.click(7 * MM, 23 * MM)
        self.assertEqual(sorted((t.x1 // MM, t.x2 // MM) for t in self.hold.now.board.tracks if t.y1 == 22 * MM), [(5, 6), (8, 10), (10, 15)])
        for one in self.hold.now.board.tracks:  # the picture and the design agree
            self.assertAlmostEqual(self.page.picture.scene.box([one.uid])[2], one.x2 + one.width / 2, delta=1)
        self.hold.undo(self.page)
        self.assertEqual(len(self.hold.now.board.tracks), 4)
        self.canvas.key("Esc")
        self.assertIs(self.canvas.tool, self.canvas.idle)

    def test_airwires_are_gathered(self):
        got = []
        tool = tools.GatherTool(self.page, "Many", "Click airwires", got.append)
        self.canvas.start(tool)
        wires = {w[0]: ((w[1][0] + w[2][0]) / 2, (w[1][1] + w[2][1]) / 2) for w in self.page.live.wires.airwires()}
        for net in ("VCC", "LED", "GND", "LED"):  # (a second click takes it out)
            self.canvas.click(*wires[net])
        self.assertEqual(tool.nets, ["VCC", "GND"])
        self.page.grab()
        self.canvas.click(1 * MM, 29 * MM)
        self.assertIn("Click on an airwire", self.said[-1])
        self.canvas.key("Enter")
        self.assertEqual((got, tool.nets), ([["VCC", "GND"]], []))
        self.canvas.key("Enter")
        self.assertEqual(len(got), 1)

    def test_replace(self):
        from fission180.electronics_pcb_replace import ReplaceWindow

        uid = self.part("R1").uid
        window = ReplaceWindow(self.page, [uid])
        self.addCleanup(window.deleteLater)
        window.search.setText("r_0603")
        self.assertTrue(window.choose("R_0603"))
        window.grab()
        window._take()
        self.assertEqual((self.hold.names, self.part("R1").name, self.part("R1").uid), (["Replace"], "R_0603", uid))
        self.hold.undo(self.page)
        self.assertEqual(self.part("R1").name, "R_0805")

    def test_push_and_shove(self):
        design = self.hold.now
        board_ops.add_track(design, [(14 * MM, 18 * MM), (14 * MM, 28 * MM)], "F.Cu", net="VCC")
        board_ops.add_track(design, [(8 * MM, 23 * MM), (10 * MM, 23 * MM)], "F.Cu", net="GND")
        self.page.read()
        self.page.start_route()
        self.canvas.tool.set_mode("push")
        self.canvas.click(10 * MM, 23 * MM)
        self.canvas.move(14 * MM, 23 * MM)
        self.canvas.tool.settle()
        self.assertTrue(self.canvas.tool.aside)
        self.assertTrue(set(self.canvas.tool.aside) & set(self.canvas.lifted))
        self.canvas.move(12 * MM, 23 * MM)
        self.canvas.tool.settle()
        self.assertFalse(self.canvas.tool.aside or self.canvas.lifted)
        self.canvas.move(14 * MM, 23 * MM)
        self.canvas.tool.settle()
        self.page.look.names = False
        self.canvas.go_to((12 * MM, 21 * MM, 16 * MM, 25 * MM), 0.9)
        shown = self.canvas.render_image()
        x, y = self.canvas.view.to_px(14.45 * MM, 23 * MM)  # it is painted where it goes, and not where it was
        self.assertGreater(shown.pixelColor(round(x), round(y)).red(), 150)
        x, y = self.canvas.view.to_px(14.2 * MM, 23 * MM)
        self.assertLess(shown.pixelColor(round(x), round(y)).red(), 150)
        self.canvas.click(14 * MM, 23 * MM)
        self.canvas.key("Esc")
        self.assertFalse(self.canvas.lifted)
        self.assertEqual(self.hold.names, ["Route GND"])
        right = max(max(one.x1, one.x2) for one in self.hold.now.board.tracks if one.net == "VCC")
        self.assertAlmostEqual(right, 14.45 * MM, delta=10)
        self.assertEqual([n.text for n in drc.check(self.hold.now).notes if n.severity == "error" and "apart" in n.text], [])

    def test_a_dragged_part_takes_only_its_own_traces_along(self):
        """R1 is dragged over the end of another trace of its net and on: that end stays, R1's own comes along."""
        design = self.hold.now
        x, y = (round(v) for v in self.pad("R1", "2"))
        own = board_ops.add_track(design, [(x, y), (x, y + 8 * MM)], "F.Cu", net="LED")
        other = board_ops.add_track(design, [(x + 4 * MM, y), (x + 4 * MM, y - 5 * MM)], "F.Cu", net="LED")
        self.page.read()
        fp = self.part("R1")
        self.canvas.press(fp.x, fp.y)
        for step in range(1, 9):
            self.canvas.move(fp.x + step * MM, fp.y)
        self.canvas.release(fp.x + 8 * MM, fp.y)
        there = {one.uid: one for one in self.hold.now.board.tracks}
        self.assertEqual((there[own[0]].x1, there[own[0]].y1), (x + 8 * MM, y))
        self.assertEqual((there[other[0]].x1, there[other[0]].y1), (x + 4 * MM, y))

    def test_putting_down_changes_only_what_moved(self):
        design = self.hold.now
        far = board_ops.add_track(design, [(5 * MM, 25 * MM), (9 * MM, 25 * MM)], "F.Cu", net="VCC")[0]
        self.page.read()
        was = {one.uid: one for one in self.hold.now.board.tracks}[far]
        fp = self.part("R1")
        self.canvas.press(fp.x, fp.y)
        self.canvas.move(fp.x, fp.y + 3 * MM)
        self.canvas.release(fp.x, fp.y + 3 * MM)
        self.assertIs({one.uid: one for one in self.hold.now.board.tracks}[far], was)

    def test_fit_is_the_board_first_then_everything(self):
        self.edit_text_far_away()
        self.canvas.pan(30, 0)
        self.canvas.fit()
        _x1, _y1, x2, _y2 = self.canvas.view.box(self.canvas.width(), self.canvas.height())
        self.assertLess(x2, 200 * MM)
        self.canvas.fit()
        _x1, _y1, x2, _y2 = self.canvas.view.box(self.canvas.width(), self.canvas.height())
        self.assertGreater(x2, 300 * MM)

    def edit_text_far_away(self):
        board_ops.add_text(self.hold.now, "a note", 300 * MM, 10 * MM, "Dwgs.User", MM)
        self.page.read()

    def test_other_layers_are_fainter_on_more_than_two(self):
        look = self.page.look
        self.assertFalse(look.fainter)
        board_ops.set_layer_count(self.hold.now, 4)
        self.page.read()
        self.assertTrue(look.fainter)
        self.page.set_look("dim", False)
        self.assertFalse(look.fainter)

    def test_layer_names(self):
        from fission180.electronics_pcb_draw import title

        board = self.hold.now.board
        glue = next(one for one in board.layers if one.name == "F.Adhes")
        glue.title = "F.Adhesive"
        self.assertEqual(title(board, "F.Adhes"), "Glue Top")
        glue.title = "Sticky"
        self.assertEqual(title(board, "F.Adhes"), "Sticky")

    def through(self, window):
        """Waits for the autorouter's thread itself, then looks once (as the window's timer does)."""
        window.work.join(60)
        self.assertFalse(window.work.is_alive())
        window._look()

    def autorouter(self, **how):
        from fission180.ecad import autoroute

        if not hasattr(autoroute, "propose"):
            self.skipTest("the autorouter with propose() is not here yet")
        window = dialogs.AutorouterWindow(self.page, **how)
        self.addCleanup(window.deleteLater)
        return window

    def test_the_autorouter(self):
        window = self.autorouter()
        count = self.page.open_count
        self.assertEqual(count, 3)
        window._take()
        self.assertFalse(window.which.isEnabled())
        self.through(window)
        self.assertEqual(self.page.open_count, 0)
        self.assertEqual(self.hold.names, ["Autorouter"])
        self.assertTrue(self.hold.now.board.tracks)
        self.assertEqual([n.text for n in drc.check(self.hold.now).notes if n.severity == "error"], [])

    def test_the_autorouter_one_net_one_layer(self):
        window = self.autorouter(nets=["LED"])
        window.layers["B.Cu"].setChecked(False)
        window._take()
        self.through(window)
        self.assertEqual({(one.net, one.layer) for one in self.hold.now.board.tracks}, {("LED", "F.Cu")})
        self.assertEqual(self.page.open_count, 2)

    def test_the_autorouter_says_what_stays_open(self):
        def fence(design):
            fp = next(one for one in design.board.footprints if one.reference == "R1")
            x1, y1, x2, y2 = board_ops.pad_box(fp, fp.pads[0])
            x1, y1, x2, y2 = x1 - 200_000, y1 - 200_000, x2 + 200_000, y2 + 200_000
            zone = model.Zone(net="", layers=list(design.board.copper), outline=[[[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]]])
            zone.keepout = {"tracks": True, "vias": True, "pads": False, "pour": True, "footprints": False}
            design.board.zones.append(zone)
            return []

        self.page.edit("Fence", fence)
        window = self.autorouter()
        window._take()
        self.through(window)
        self.assertEqual(window.rest.count(), self.page.open_count)
        self.assertFalse(window.rest.isHidden() or window.tips.isHidden())
        self.assertIn("no way out of R1.1", window.rest.item(0).text())
        self.assertIn("No trace gets out of R1.1", window.tips.text())
        window._go(window.rest.item(0))
        self.assertEqual((window.ok.text(), window.ok.isEnabled()), ("Route Again", True))
        self.assertEqual(self.hold.names, ["Fence", "Autorouter"])

    def test_the_autorouter_cancelled(self):
        window = self.autorouter()
        for box in window.layers.values():
            box.setChecked(False)
        window._take()
        self.assertEqual(window.wrong.text(), "Choose a layer.")
        window.layers["F.Cu"].setChecked(True)
        window._take()
        window.reject()
        self.through(window)
        self.assertEqual(self.hold.names, [])
        self.assertEqual(self.hold.now.board.tracks, [])


if __name__ == "__main__":
    unittest.main()
