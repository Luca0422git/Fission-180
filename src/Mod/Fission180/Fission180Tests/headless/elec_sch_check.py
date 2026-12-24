# SPDX-License-Identifier: LGPL-2.1-or-later
"""The schematic editor (electronics_sch_ui.py, _tools, _panels, _draw) without a screen: a page on a design of a document that has
no window, driven by the mouse and the keys of its canvas. Run with FreeCAD's own Python by unit/test_ecad_canvas_qt.py."""

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
for _place in (os.path.join(sys.prefix, "lib"),):
    if _place not in sys.path:
        sys.path.insert(0, _place)

import FreeCAD as App  # noqa: E402
import FreeCADGui  # noqa: E402,F401

from fission180.compat import QtCore, QtWidgets  # noqa: E402

APP = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

from fission180 import electronics, electronics_probe  # noqa: E402
from fission180 import electronics_sch_tools as tools  # noqa: E402
from fission180 import electronics_sch_ui as ui  # noqa: E402
from fission180.ecad import model as m  # noqa: E402
from fission180.ecad import netlist, sch_ops  # noqa: E402

G = 2_540_000


class Case(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("SchCheck")
        self.doc.UndoMode = 1
        self.obj = electronics.create(self.doc, "Lamp")
        self.page = ui.SchematicPage(self.obj)
        self.page.resize(1400, 900)
        self.canvas = self.page.canvas
        self.canvas.fit()

    def tearDown(self):
        self.page.closing()
        self.page.deleteLater()
        App.closeDocument(self.doc.Name)
        APP.processEvents()

    @property
    def sheet(self):
        return sch_ops.sheet_of(self.page.design, self.page.sheet)

    def nets(self):
        """{(part, pin): net} with only what is connected."""
        return {pad: net for pad, net in self.page.nets.pads.items() if not net.startswith("unconnected-")}

    def pin(self, name, number):
        _file, x, y = sch_ops.pin_place(self.page.design, name, number)
        return x, y

    def put(self, name, x, y, angle=0):
        self.page.place_component(name, angle=angle)
        self.canvas.click(x * G, y * G)
        self.canvas.cancel()
        return next(reversed(self.sheet.symbols))

    def lamp(self):
        """J1 - R1 - D1 in a row, no net yet."""
        self.put("Pin header 1x02", 20, 20)
        self.put("Resistor 0805", 30, 15, 90)
        self.put("LED 0805", 40, 15, 180)

    def wire(self, *points):
        self.page.net()
        for point in points:
            self.canvas.click(*point)


class Placing(Case):
    def test_one_after_the_other_until_esc(self):
        self.page.place_component("Resistor 0805")
        for x in (10, 20, 30):
            self.canvas.click(x * G, 10 * G)
        self.assertEqual([netlist.reference_of(one, self.page.path) for one in self.sheet.symbols], ["R1", "R2", "R3"])
        for one in self.sheet.symbols:
            for _pin, x, y in sch_ops.pin_places(self.page.design, one):
                self.assertEqual((x % 1_270_000, y % 1_270_000), (0, 0))
        self.canvas.cancel()
        self.assertIs(self.canvas.tool, self.canvas.idle)
        self.assertEqual(self.doc.UndoCount, 4)  # the design itself and three parts
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(len(self.sheet.symbols), 2)
        self.assertEqual(len([key for key in self.canvas.scene.keys if isinstance(key, str)]), 2)

    def test_turned_on_the_pointer(self):
        tool = self.page.place_component("Resistor 0805")
        tool.move(10 * G, 10 * G)
        tool.right(10 * G, 10 * G)
        self.assertEqual(tool.angle, 90)
        tool.middle(0, 0)
        self.assertEqual(tool.flipped, "y")
        self.canvas.click(10 * G, 10 * G)
        one = self.sheet.symbols[0]
        self.assertEqual((one.angle, one.mirror), (90, "y"))

    def test_every_part_of_the_library_hangs_on_the_pointer(self):
        from fission180.ecad import parts

        for part in parts.library().parts:
            tool = tools.PlaceTool(self.page, part)
            self.assertTrue(tool.items, part.name)
        for symbol in parts.library().symbols:
            self.assertTrue(tools.PlaceTool(self.page, symbol).items, symbol.name)


class Nets(Case):
    def test_the_lamp(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.assertEqual(self.canvas.tool.points, [])  # a pin ends it, the tool waits for the next one
        self.canvas.click(*self.pin("R1", 2))
        self.canvas.click(*self.pin("D1", 2))
        self.canvas.click(*self.pin("D1", 1))
        self.canvas.click(*self.pin("J1", 2))
        self.canvas.cancel()
        nets = self.nets()
        self.assertEqual(nets[("J1", "1")], nets[("R1", "1")])
        self.assertEqual(nets[("R1", "2")], nets[("D1", "2")])
        self.assertEqual(nets[("D1", "1")], nets[("J1", "2")])
        self.assertEqual(len(set(nets.values())), 3)
        for wire in self.sheet.wires:  # right angles only
            (x1, y1), (x2, y2) = wire.points
            self.assertTrue(x1 == x2 or y1 == y2)

    def test_corners_back_and_the_open_end(self):
        self.page.net()
        tool = self.canvas.tool
        self.canvas.click(10 * G, 10 * G)
        self.canvas.click(20 * G, 10 * G)
        self.canvas.click(20 * G, 20 * G)
        self.assertEqual(tool.points, [(10 * G, 10 * G), (20 * G, 10 * G), (20 * G, 20 * G)])
        self.assertTrue(tool.half_done())
        tool.key("Ctrl+Z")
        self.assertEqual(len(tool.points), 2)
        self.assertEqual(self.sheet.wires, [])
        tool.move(30 * G, 15 * G)
        before = tool.chain
        tool.right(0, 0)
        self.assertNotEqual(before, tool.chain)
        tool.double(20 * G, 10 * G)
        self.assertEqual(len(self.sheet.wires), 1)

    def test_a_net_that_ends_on_a_net_gets_a_dot(self):
        self.wire((10 * G, 10 * G), (30 * G, 10 * G))
        self.canvas.key("Enter")
        self.canvas.cancel()
        self.wire((20 * G, 20 * G), (20 * G, 10 * G))
        self.assertEqual([(one.x, one.y) for one in self.sheet.junctions], [(20 * G, 10 * G)])

    def test_two_named_nets_ask_which_name_stays(self):
        page = self.page
        page.do("t", sch_ops.wire, [(10 * G, 10 * G), (20 * G, 10 * G)], page.sheet)
        page.do("t", sch_ops.wire, [(30 * G, 10 * G), (40 * G, 10 * G)], page.sheet)
        page.do("t", sch_ops.label, "RED", 10 * G, 10 * G, page.sheet)
        page.do("t", sch_ops.label, "BLUE", 40 * G, 10 * G, page.sheet)
        self.wire((20 * G, 10 * G), (30 * G, 10 * G))
        self.assertEqual(page.strip.choices, ["RED", "BLUE", "Both"])
        page.strip.take("BLUE")
        self.assertEqual({one.text for one in self.sheet.labels}, {"BLUE"})
        self.assertTrue(page.strip.isHidden())


class Changing(Case):
    def test_moving_takes_the_nets_along_and_is_one_step(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.canvas.cancel()
        before, count = self.nets(), self.doc.UndoCount
        one = sch_ops.symbol_called(self.page.design, "R1")[0][2]
        at = (one.x, one.y)
        self.canvas.choose([one.uid])
        self.canvas.move(*at)
        self.page.move_chosen()  # (it hangs on the pointer at once)
        self.canvas.click(at[0] + 3 * G, at[1] + 4 * G)
        self.canvas.cancel()
        one = sch_ops.symbol_called(self.page.design, "R1")[0][2]
        self.assertEqual((one.x, one.y), (at[0] + 3 * G, at[1] + 4 * G))
        self.assertEqual(self.nets(), before)
        self.assertEqual(self.doc.UndoCount, count + 1)

    def test_arrows_turn_delete_copy(self):
        self.lamp()
        one = self.sheet.symbols[1]
        x = one.x
        self.canvas.choose([one.uid])
        self.page._key("Right")
        self.assertEqual(self.sheet.symbols[1].x, x + G)
        self.page._key("Space")
        self.assertEqual(self.sheet.symbols[1].angle, 180)
        self.page.mirror()
        self.assertEqual(self.sheet.symbols[1].mirror, "y")
        self.assertTrue(self.page._key("Ctrl+C"))
        self.assertTrue(self.page._key("Ctrl+V"))
        self.canvas.click(60 * G, 40 * G)
        self.assertEqual([netlist.reference_of(s, self.page.path) for s in self.sheet.symbols], ["J1", "R1", "D1", "R2"])
        self.assertEqual(self.canvas.selection, [self.sheet.symbols[3].uid])
        self.page._key("Del")
        self.assertEqual(len(self.sheet.symbols), 3)
        self.assertEqual(self.canvas.selection, [])

    def test_a_chosen_text_is_hidden_not_deleted(self):
        self.lamp()
        one = self.sheet.symbols[1]
        self.canvas.choose([("field", one.uid, "Value")])
        self.page.delete()
        self.assertTrue(m.find_field(self.sheet.symbols[1], "Value").hidden)
        self.assertEqual(len(self.sheet.symbols), 3)

    def test_a_part_that_only_hung_on_the_pointer_is_not_in_the_design(self):
        self.page.place_component("LED 0805")
        self.canvas.move(20 * G, 20 * G)
        self.canvas.cancel()
        library = self.page.design.library
        self.assertEqual((library.parts, library.footprints), ([], []))

    def test_value_in_place(self):
        self.lamp()
        one = self.sheet.symbols[1]
        self.canvas.choose([one.uid])
        box = self.page.value_it()
        self.assertEqual(box.text(), "10k")
        box.setText("330")
        box.take()
        self.assertEqual(m.field_value(self.sheet.symbols[1], "Value"), "330")

    def test_a_refused_name_keeps_the_box_open(self):
        self.lamp()
        one = self.sheet.symbols[1]
        box = self.page.edit_field(one.uid, "Reference")
        box.setText("J1")
        box.take()
        self.assertEqual(netlist.reference_of(self.sheet.symbols[1], self.page.path), "R1")

    def test_name_a_net(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.canvas.cancel()
        box = self.page.edit_name(self.sheet.wires[0].uid)
        box.setText("VIN")
        box.take()
        self.assertEqual(self.nets()[("J1", "1")], "VIN")
        self.assertEqual([(one.kind, one.text) for one in self.sheet.labels], [("global", "VIN")])

    def test_marks_labels_shapes(self):
        self.lamp()
        self.page.no_connect()
        self.canvas.click(*self.pin("J1", 2))
        self.assertEqual([(one.x, one.y) for one in self.sheet.no_connects], [self.pin("J1", 2)])
        self.canvas.click(*self.pin("J1", 2))
        self.assertEqual(self.sheet.no_connects, [])
        self.canvas.click(50 * G, 50 * G)
        self.assertEqual(self.sheet.no_connects, [])
        for kind, points in (("rect", 2), ("circle", 2), ("arc", 3)):
            self.page.shape(kind)
            for n in range(points):
                self.canvas.click((60 + 4 * n) * G, (40 + 2 * n * n) * G)
        self.assertEqual([one.kind for one in self.sheet.graphics], ["rect", "circle", "arc"])
        self.page.shape("line")
        self.canvas.click(5 * G, 40 * G)
        self.canvas.click(9 * G, 40 * G)
        self.canvas.tool.key("Enter")
        self.assertEqual(self.sheet.graphics[-1].kind, "polyline")
        self.page.start_label()
        self.canvas.click(*self.pin("R1", 2))
        box = self.canvas.box
        box.setText("LED_A")
        box.take()
        self.assertEqual(self.nets().get(("R1", "2")), "LED_A")

    def test_align(self):
        for x, y in ((10, 10), (20, 12), (30, 15)):
            self.put("Resistor 0805", x, y)
        self.page.align_to([one.uid for one in self.sheet.symbols], "top")
        self.assertEqual(len({one.y for one in self.sheet.symbols}), 1)

    def test_replace_keeps_the_place_the_name_and_the_nets(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.canvas.cancel()
        self.page.do("Value", sch_ops.set_field, self.sheet.symbols[1].uid, "Value", "47")
        before = self.nets()
        self.canvas.choose([self.sheet.symbols[1].uid])
        self.page.replace()
        self.assertTrue(self.page.place_panel.choose("Resistor 0603") or self._all_closed("Resistor 0603"))
        self.page.place_panel.place()
        one = sch_ops.symbol_called(self.page.design, "R1")[0][2]
        self.assertIn("0603", m.field_value(one, "Footprint"))
        self.assertEqual(m.field_value(one, "Value"), "47")
        self.assertEqual(self.nets(), before)

    def test_a_part_made_in_the_library_is_in_the_list_at_once(self):
        from fission180.ecad import lib_ops

        panel = self.page.place_panel
        self.assertTrue(panel.choose("Resistor 0805"))
        panel.tree.currentItem().parent().setExpanded(True)
        with electronics.edit(self.obj, "New Component", {"library"}) as design:
            lib_ops.new_part(design, "Mine", "U")
        self.page.refresh()
        self.assertEqual((panel.tree.topLevelItem(0).text(0), panel.tree.topLevelItem(0).child(0).text(0)), ("In this design (1)", "Mine"))
        self.assertTrue(panel.tree.topLevelItem(0).isExpanded())
        self.assertEqual((panel.part.name, panel.tree.currentItem().text(0)), ("Resistor 0805", "Resistor 0805"))
        self.assertTrue(panel.tree.currentItem().parent().isExpanded())
        self.doc.undo()
        self.page.refresh()
        self.assertFalse(panel.choose("Mine"))

    def _all_closed(self, name):
        panel = self.page.place_panel
        panel.search.setText(name)
        panel.fill()
        return panel.choose(name)

    def test_breakouts(self):
        self.lamp()
        self.page.do("t", sch_ops.net_breakout, self.sheet.symbols[1].uid, self.page.sheet)
        self.assertEqual({one.text for one in self.sheet.labels}, {"R1_1", "R1_2"})
        self.assertEqual(self.nets()[("R1", "1")], "R1_1")
        self.page.do("t", sch_ops.wire, [(50 * G, 10 * G), (50 * G, 30 * G)], self.page.sheet, bus=True)
        self.page.do("t", sch_ops.label, "D[0..3]", 50 * G, 10 * G, self.page.sheet)
        bus = next(one for one in self.sheet.wires if one.bus)
        self.page.do("t", sch_ops.bus_breakout, bus.uid, 50 * G, 14 * G, self.page.path)
        self.assertEqual(len(self.sheet.entries), 4)
        names = {self.page.net_name(one.uid) for one in self.sheet.wires if not one.bus}
        self.assertTrue({"D0", "D1", "D2", "D3"} <= names, names)


class Sheets(Case):
    def test_new_enter_rename_delete(self):
        self.lamp()
        self.page.new_sheet()
        self.assertEqual(self.page.sheets_bar.tabs.count(), 2)
        self.assertEqual(self.page.sheets_bar.tabs.currentIndex(), 1)
        self.put("Resistor 0805", 10, 10)
        self.assertEqual(sorted(self.page.nets.parts), ["D1", "J1", "R1", "R2"])
        self.assertIsNone(self.page.rename_sheet(self.page.path, "Power"))
        self.assertEqual(self.page.sheets_bar.tabs.tabText(1), "Power")
        path = self.page.path
        self.page.show_sheet(self.page.design.schematic.root)
        self.assertEqual(len(self.sheet.sheets), 1)
        self.page._opened(self.sheet.sheets[0].uid)
        self.assertEqual(self.page.path, path)
        self.page.delete_sheet(path)
        self.assertEqual(self.page.sheets_bar.tabs.count(), 1)
        self.assertEqual(sorted(self.page.nets.parts), ["D1", "J1", "R1"])
        self.doc.undo()
        APP.processEvents()
        self.page.refresh()
        self.assertEqual(self.page.sheets_bar.tabs.count(), 2)

    def test_a_port_goes_to_the_box(self):
        self.page.new_sheet("Filter")
        self.page.port()
        self.canvas.click(10 * G, 10 * G)
        self.canvas.box.setText("OUT")
        self.canvas.box.take()
        box = self.page.design.schematic.top.sheets[0]
        self.assertEqual([pin.text for pin in box.pins], ["OUT"])


class Panels(Case):
    def test_place_panel(self):
        panel = self.page.place_panel
        panel.search.setText("led 0805")
        panel.fill()
        self.assertEqual(panel.part.name.split()[0], "LED")
        self.assertIsNotNone(panel.symbol.scene)
        self.assertIsNotNone(panel.footprint.scene)
        panel.place()
        self.assertIsInstance(self.canvas.tool, tools.PlaceTool)
        panel.search.setText("nothing like this")
        panel.fill()
        self.assertFalse(panel.button.isEnabled())
        self.assertIn("Nothing found", panel.words.text())

    def test_inspector(self):
        self.lamp()
        panel = self.page.inspector
        self.canvas.choose([one.uid for one in self.sheet.symbols[1:]])
        self.assertEqual(panel.rows["Value"].placeholderText(), "(several)")
        self.assertNotIn("Name", panel.rows)
        panel.rows["Value"].setText("X")
        panel.rows["Value"].editingFinished.emit()
        APP.processEvents()
        self.assertEqual([m.field_value(one, "Value") for one in self.sheet.symbols[1:]], ["X", "X"])
        self.canvas.choose([self.sheet.symbols[1].uid])
        panel.rows["Fitted"].click()
        APP.processEvents()
        self.assertFalse(self.sheet.symbols[1].fitted)
        table = panel.rows["Attributes"]
        table.item(table.rowCount() - 1, 0).setText("MPN")
        table.item(table.rowCount() - 1, 1).setText("RC0805")
        APP.processEvents()
        self.assertEqual(m.field_value(self.sheet.symbols[1], "MPN"), "RC0805")
        self.assertIn("not connected", panel.rows["Pins"].text())
        self.canvas.choose([])
        self.assertIn("Paper", panel.rows)

    def test_find(self):
        self.lamp()
        self.page.new_sheet()
        find = self.page.finder
        self.assertTrue(find.go("part", "R1"))
        self.assertEqual(self.page.sheet, self.page.design.schematic.root)
        self.assertEqual(self.canvas.selection, [self.sheet.symbols[1].uid])
        find.refresh(True)
        self.assertEqual(find.table.topLevelItemCount(), 3)

    def test_cross_probe(self):
        self.lamp()
        heard = []
        hear = lambda obj, source, chosen: heard.append((source, chosen))  # noqa: E731
        electronics_probe.hear(hear)
        try:
            one = self.sheet.symbols[1]
            self.canvas.choose([one.uid])
            self.assertEqual((heard[-1][0], list(heard[-1][1].parts)), ("schematic", ["/" + one.uid]))
            self.canvas.choose([])
            electronics_probe.say(self.obj, "board", ["/" + one.uid])
            self.assertIn((one.uid, "probe"), self.page._probe_keys())
        finally:
            electronics_probe.deaf(hear)

    def test_every_command(self):
        """Each command starts on an empty sheet and on one with parts, and Esc leaves it."""
        ask = QtWidgets.QFileDialog.getOpenFileName
        QtWidgets.QFileDialog.getOpenFileName = staticmethod(lambda *_a, **_k: ("", ""))  # (Run Script asks for a file: Cancel)
        self.addCleanup(setattr, QtWidgets.QFileDialog, "getOpenFileName", ask)
        self.lamp()
        for chosen in ([], [self.sheet.symbols[1].uid]):
            for name, command in ui.COMMANDS.items():
                if name in ("Fission180_ElecSchAlign", "Fission180_ElecSchGrid"):  # (they open a menu)
                    continue
                with self.subTest(name, chosen=len(chosen)):
                    self.canvas.choose([key for key in chosen if self.page.thing(key) is not None])
                    getattr(self.page, command.method)(*command.args)
                    self.canvas.cancel()
                    self.canvas.stop()

    def test_the_menu(self):
        self.lamp()
        for keys in ([], [self.sheet.symbols[0].uid], [("field", self.sheet.symbols[0].uid, "Value")]):
            self.canvas.choose(keys)
            entries = self.page._menu(0, 0, keys)
            self.assertTrue(any(entry for entry in entries))


class Simulating(Case):
    """The Simulate panel (electronics_sim_ui.py) on J1 - R1 - D1 with +5V at J1."""

    def setUp(self):
        super().setUp()
        self.lamp()
        for a, b in ((("J1", 1), ("R1", 1)), (("R1", 2), ("D1", 2)), (("D1", 1), ("J1", 2))):
            self.wire(self.pin(*a), self.pin(*b))
            self.canvas.cancel()
        self.page.do("t", sch_ops.label, "+5V", *self.pin("J1", 1), self.page.sheet)
        self.page.do("t", sch_ops.label, "GND", *self.pin("J1", 2), self.page.sheet)
        self.panel = self.page.simulation()
        APP.processEvents()

    def finish(self):
        """Waits for the solver's own end."""
        work = self.panel.work
        self.assertIsNotNone(work, self.panel.said.text())
        work.thread.join(60)
        self.assertTrue(work.done())
        self.panel._look()

    def test_at_rest_the_nets_say_their_voltage(self):
        self.assertTrue(self.panel.run())
        self.assertFalse(self.panel.run())  # (one at a time)
        self.finish()
        self.assertEqual(self.page.net_values["+5V"], "5 V")
        self.assertEqual(self.page.net_values["GND"], "0 V")
        self.assertTrue(self.canvas.scene.has(("value", "+5V")))
        self.assertEqual([line.references for line in self.panel.verdict.of("left")], [["J1"]])
        tags = [item for item in self.canvas.scene.items if item.layer == "values"]
        others = [item.box for item in self.canvas.scene.items if item.layer in ("symbols", "texts", "joints")]
        for tag in tags:
            x1, y1, x2, y2 = tag.box
            self.assertFalse([b for b in others if b[0] < x2 and x1 < b[2] and b[1] < y2 and y1 < b[3]], tag.key)
        steps = self.doc.UndoCount
        self.page.show_net_values({})
        self.assertFalse(self.canvas.scene.has(("value", "+5V")))
        self.assertEqual(self.doc.UndoCount, steps)

    def lines(self):
        tree = self.panel.lines
        return [tree.topLevelItem(n) for n in range(tree.topLevelItemCount())]

    def click(self, item):
        self.panel.lines.itemClicked.emit(item, 0)
        APP.processEvents()

    def test_the_verdict_and_its_clicks(self):
        self.page.do("t", sch_ops.set_value, sch_ops.symbol_called(self.page.design, "R1")[0][2].uid, "47")
        self.panel.run()
        self.finish()
        self.assertFalse(self.panel.verdict_head.isHidden())
        self.assertIn("more than", self.panel.verdict_head.text())
        self.assertEqual(self.page.results().verdict.text(), self.panel.verdict_head.text())
        led = next(item for item in self.lines() if item.text(0).startswith("D1: "))
        self.assertIn("A larger resistor helps", led.text(0))
        self.click(led)
        self.assertEqual(list(self.canvas.selection), [sch_ops.symbol_called(self.page.design, "D1")[0][2].uid])
        self.assertIs(self.page.panels.currentWidget(), self.panel)
        # what the rule check finds about a part that took no part, of the drawing as it is now
        self.page.do("t", sch_ops.delete, [sch_ops.symbol_called(self.page.design, "J1")[0][2].uid])
        self.assertTrue(self.panel.verdict_head.isHidden())
        self.assertIn("changed", self.panel.said.text())
        self.put("ATtiny85-20PU", 60, 40)
        self.panel.run()
        self.finish()
        left = next(item for item in self.lines() if "was not simulated" in item.text(0))
        self.assertIn("Its wiring: ", left.text(0))
        self.assertGreater(left.childCount(), 0)
        kind, key = left.child(0).data(0, QtCore.Qt.UserRole)
        self.assertEqual(kind, "finding")
        self.click(left.child(0))
        self.assertIs(self.page.panels.currentWidget(), self.page.errors)
        self.assertEqual([item.data(0, QtCore.Qt.UserRole) for item in self.page.errors.tree.selectedItems()], [key])

    def test_other_settings_take_the_verdict_away(self):
        self.panel.run()
        self.finish()
        self.panel.supply_at("+5V")
        self.panel._set(lambda setup: setup["supplies"].update({"+5V": {"kind": "dc", "v": "9"}}))
        self.assertIsNone(self.panel.verdict)
        self.assertIn("settings have changed", self.panel.said.text())

    def test_a_switch_is_closed_undone_and_saved(self):
        self.assertTrue(self.panel.switch_head.isHidden())
        self.put("Push button 6 x 6 mm", 60, 30)
        self.panel.refresh()
        (name,) = self.panel.switch_rows
        box = self.panel.switch_rows[name]
        self.assertEqual([box.itemData(n) for n in range(box.count())], ["open", "closed"])
        self.panel.run()
        self.finish()
        box.setCurrentIndex(1)
        box.activated.emit(1)
        APP.processEvents()
        self.assertEqual(self.page.design.simulation["switches"], {name: "closed"})
        self.finish()  # (it was worked out again by itself)
        self.assertEqual(self.panel.ready.deck.switches, {name: "closed"})
        self.assertIsNotNone(self.panel.verdict)
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(self.panel.switch_rows[name].currentData(), "open")

    def test_a_changed_drawing_takes_its_values_away(self):
        self.panel.run()
        self.finish()
        self.put("Resistor 0805", 60, 30)
        APP.processEvents()
        self.assertEqual(self.page.net_values, {})
        self.assertFalse(self.canvas.scene.has(("value", "+5V")))
        self.assertIn("changed", self.panel.said.text())

    def test_over_time_with_a_sine_and_a_probe(self):
        self.panel._set(lambda setup: setup.update(kind="tran"))
        self.assertEqual(set(self.panel.rows), {"stop", "step", "ground"})
        self.panel.supply_at("+5V")
        self.panel._set(lambda setup: setup["supplies"].update({"+5V": {"kind": "sine", "height": "5", "rate": "1k"}}))
        self.assertIn("rate", self.panel.source_rows)
        self.panel.run()
        self.finish()
        plot = self.page.results().plot
        self.assertIn("V(+5V)", [one.name for one in plot.curves])
        self.assertAlmostEqual(plot.x[-1], 5e-3)
        self.assertGreater(max(next(one for one in plot.curves if one.name == "V(+5V)").values), 4.9)
        self.panel.probe("I(R1)")
        self.assertEqual(plot.units(), ["V", "A"])
        self.panel.probe("I(R1)", on=False)
        self.assertNotIn("I(R1)", [one.name for one in plot.curves])

    def test_a_blinker_starts_over_time_and_the_rest_offers_it(self):
        from fission180.ecad import script_sch
        from Fission180Tests.unit.test_ecad_script import BLINK

        def work(design):
            design.schematic.sheets[self.page.sheet] = m.Sheet()
            script_sch.run(design, BLINK)
            return sch_ops.Did(self.page.sheet)

        self.page.do("Blinker", work)
        APP.processEvents()
        self.assertEqual((self.panel.kind.currentData(), self.panel.rows["stop"].text()), ("tran", "3 s"))
        self.panel._set(lambda setup: setup.update(kind="op"))
        self.panel.run()
        self.finish()
        first = self.panel.lines.topLevelItem(0)
        self.assertTrue(first.text(0).startswith("At rest cannot show whether D1 blinks") and first.text(0).endswith("Click here to see it over time (3 s)."), first.text(0))
        self.panel.lines.itemClicked.emit(first, 0)
        APP.processEvents()
        self.assertEqual(self.panel.kind.currentData(), "tran")
        self.finish()
        said = [self.panel.lines.topLevelItem(n).text(0) for n in range(self.panel.lines.topLevelItemCount())]
        self.assertTrue(said[0].startswith("D1 blinks: 1.4 times a second"), said)
        self.assertIn("J1: a connector, nothing to simulate.", said)
        self.assertIn("D1 blinks.", self.page.results().verdict.text())
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(self.panel.kind.currentData(), "op")

    def test_a_typed_field_is_kept_and_undone(self):
        self.panel._set(lambda setup: setup.update(kind="tran"))
        box = self.panel.rows["stop"]
        box.setText("2 ms")
        box.editingFinished.emit()
        APP.processEvents()
        self.assertEqual(self.panel.setup()["tran"]["stop"], "2 ms")
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(self.panel.setup()["tran"]["stop"], "5 ms")
        self.assertEqual(self.panel.rows["stop"].text(), "5 ms")

    def test_words_instead_of_a_wrong_number(self):
        self.panel._set(lambda setup: (setup.update(kind="tran"), setup["tran"].update(stop="soon")))
        self.assertFalse(self.panel.run())
        self.assertIn("no number", self.panel.said.text())
        self.assertTrue(self.panel.run_button.isEnabled())

    def test_stop(self):
        self.panel._set(lambda setup: (setup.update(kind="tran"), setup["tran"].update(stop="5", step="1u"), setup["supplies"].update({"+5V": {"kind": "sine", "rate": "1k"}})))
        self.panel.run()
        self.assertTrue(self.panel.stop_button.isEnabled())
        self.panel.stop()
        self.finish()
        self.assertTrue(self.panel.run_button.isEnabled())
        self.assertFalse(self.panel.stop_button.isEnabled())

    def test_the_voltage_probe_reads_a_click(self):
        self.page.probe_tool()
        x, y = self.pin("R1", 1)
        self.canvas.click(x - G, y)
        self.canvas.cancel()
        self.assertEqual(self.panel.setup()["probes"], ["V(+5V)"])

    def test_add_model(self):
        uid = sch_ops.symbol_called(self.page.design, "J1")[0][2].uid
        self.panel.add_model(uid)
        self.panel._put_model({"device": "R"})
        self.assertIn("params", self.panel.model_rows)
        self.panel._put_model({"params": "r=1k"})
        self.panel.run()
        self.finish()
        self.assertAlmostEqual(self.panel.result["I(J1)"][0], 0.005, 6)
        self.panel._put_model({"device": "-"})
        self.assertFalse(sch_ops.find(self.page.design, uid)[1].in_simulation)
        self.panel._put_model({"device": ""})
        one = sch_ops.find(self.page.design, uid)[1]
        self.assertTrue(one.in_simulation)
        self.assertEqual(m.field_value(one, "Sim.Device"), "")

    def test_the_plot(self):
        from fission180.electronics_plot import Curve, Plot, ticks

        plot = Plot()
        plot.resize(600, 300)
        xs = [10 * 1.01**n for n in range(1200)]
        plot.set_curves(xs, [Curve("V(A)", "dB", [-n / 20 for n in range(1200)]), Curve("P(V(A))", "°", [0.0] * 1200, 1)], ("Frequency", "Hz"), True)
        self.assertAlmostEqual(plot.x_at(plot.px(1000)), 1000, 3)
        plot.zoom(4, plot.px(1000))
        self.assertTrue(plot.window[0] < 1000 < plot.window[1])
        self.assertFalse(plot.grab().isNull())
        plot.show_all()
        self.assertEqual(plot.seen(), (xs[0], xs[-1]))
        self.assertEqual([round(v, 6) for v in ticks(0, 1, 5)], [0, 0.2, 0.4, 0.6, 0.8, 1.0])
        self.assertEqual(plot.reading(10)[0][1], "V(A)  0 dB")


class Classes(Case):
    def test_a_net_gets_a_class_from_the_menu(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.canvas.cancel()
        uid = self.sheet.wires[0].uid
        self.assertEqual(self.page.class_of(uid), "Default")
        self.assertIsNone(self.page._refused("Net Class", sch_ops.net_class, uid, "Power", self.page.path, None))
        self.assertEqual(self.page.class_of(uid), "Power")
        entries = {entry[0]: entry for entry in self.page.class_entries(uid) if entry}
        self.assertTrue(entries["Power"][3])
        flag = next(one for one in self.sheet.labels if one.kind == "class")
        self.assertTrue(self.canvas.scene.has(flag.uid))
        entries["Default"][1]()
        self.assertEqual(self.page.class_of(uid), "Default")
        self.assertFalse(self.canvas.scene.has(flag.uid))
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(self.page.class_of(uid), "Power")
        self.canvas.choose([uid])
        self.page.net_class()
        menu = self.page.findChild(QtWidgets.QMenu, "Fission180ElecClassMenu")
        self.assertIn("New Class...", [action.text() for action in menu.actions()])
        menu.close()

    def test_the_panels_are_as_wide_as_their_tabs(self):
        self.page.simulation()
        self.assertGreaterEqual(self.page.panels.minimumWidth(), self.page.panels.tabBar().sizeHint().width())


class Order(Case):
    def test_a_step_runs_without_the_sweep(self):
        import gc

        during, usual = [], gc.get_threshold()
        self.page.do("Look", lambda design: during.append(gc.get_threshold()) or sch_ops.Did(self.page.sheet))
        self.page.do("Fail", lambda design: 1 / 0)
        self.assertEqual(during, [(*usual[:2], 1_000_000)])
        self.assertEqual(gc.get_threshold(), usual)
        self.assertTrue(gc.isenabled())

    def test_optimize_joins_the_pieces(self):
        with electronics.edit(self.obj, "t") as design:
            sch_ops.sheet_of(design, self.page.sheet).wires = [m.Wire([(a * G, 10 * G), (b * G, 10 * G)]) for a, b in ((10, 15), (15, 20), (20, 30))]
        APP.processEvents()
        self.assertTrue(self.page.optimize())
        self.assertEqual(len(self.sheet.wires), 1)
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(len(self.sheet.wires), 3)

    def test_two_pins_change_places(self):
        self.lamp()
        self.wire(self.pin("J1", 1), self.pin("R1", 1))
        self.canvas.cancel()
        old, one, two = self.nets(), self.pin("R1", 1), self.pin("R1", 2)
        self.page.pin_swap()
        self.canvas.click(*one)
        self.canvas.click(*self.pin("D1", 1))  # (another part: refused, and the first pin has to be clicked again)
        self.canvas.click(*one)
        self.canvas.tool.move(*two)
        self.canvas.grab()
        self.canvas.click(*two)
        nets = self.nets()
        self.assertEqual(nets.get(("R1", "2")), nets[("J1", "1")])
        self.assertNotIn(("R1", "1"), nets)
        self.assertEqual((self.pin("R1", 2), self.pin("R1", 1)), (one, two))
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(self.nets(), old)

    def test_a_wire_is_split(self):
        self.page.net()
        self.canvas.click(10 * G, 10 * G)
        self.canvas.click(30 * G, 10 * G)
        self.canvas.tool.double(30 * G, 10 * G)
        self.canvas.cancel()
        self.assertEqual(len(self.sheet.wires), 1)
        self.page.start_split()
        self.canvas.click(24 * G, 10 * G)
        self.assertTrue(self.canvas.tool.half_done())
        self.canvas.tool.move(24 * G, 14 * G)
        self.canvas.grab()
        self.canvas.click(24 * G, 14 * G)
        ends = {point for wire in self.sheet.wires for point in map(tuple, wire.points)}
        self.assertEqual(ends, {(10 * G, 10 * G), (24 * G, 10 * G), (24 * G, 14 * G), (30 * G, 14 * G), (30 * G, 10 * G)})
        self.canvas.click(12 * G, 10 * G)  # the next one; right click: the other end goes along
        side = self.canvas.tool.side
        self.canvas.tool.right(0, 0)
        self.assertNotEqual(self.canvas.tool.side, side)
        self.canvas.cancel()
        self.assertFalse(self.canvas.tool.half_done())
        self.doc.undo()
        APP.processEvents()
        self.assertEqual(len(self.sheet.wires), 1)

    def test_a_corner_is_cut_off_and_made_again(self):
        with electronics.edit(self.obj, "t") as design:
            sch_ops.wire(design, [(10 * G, 10 * G), (20 * G, 10 * G), (20 * G, 20 * G)])
        APP.processEvents()
        self.page.miter()
        self.canvas.click(20 * G, 10 * G)
        self.assertEqual(len(self.sheet.wires), 3)
        self.canvas.click(int(19.5 * G), int(10.5 * G))
        self.assertEqual(sorted(sorted(map(tuple, wire.points)) for wire in self.sheet.wires), [[(10 * G, 10 * G), (20 * G, 10 * G)], [(20 * G, 10 * G), (20 * G, 20 * G)]])
        self.canvas.click(10 * G, 10 * G)
        self.assertEqual(len(self.sheet.wires), 2)

    def test_layers_hide_and_come_back(self):
        self.lamp()
        steps, uid = self.doc.UndoCount, self.sheet.symbols[1].uid
        x, y = self.sheet.symbols[1].x, self.sheet.symbols[1].y
        self.assertTrue(self.canvas.pick(x, y))
        self.page.show_layers("Symbols", False)
        self.assertFalse([key for key in self.canvas.pick(x, y) if key == uid])
        self.page.refresh()
        self.assertFalse(next(one for one in self.canvas.scene.layers if one.name == "symbols").visible)
        entries = [entry for entry in self.page.layer_entries() if entry]
        self.assertEqual([entry[3] for entry in entries[:2]], [False, True])
        entries[-1][1]()
        self.assertTrue(self.canvas.pick(x, y))
        self.assertEqual(self.doc.UndoCount, steps)


class Scripts(Case):
    def write(self, text):
        import tempfile

        path = os.path.join(tempfile.mkdtemp(), "s.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_a_script_runs_in_one_step(self):
        steps = self.doc.UndoCount
        path = self.write('''[{"do": "place", "part": "Resistor 0805", "ref": "R1", "nets": {"1": "+5V", "2": "OUT"}},
            {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "OUT", "K": "GND"}}]''')
        self.assertTrue(self.page.run_script(path), self.page.words.text())
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.assertEqual(self.nets()[("R1", "2")], self.nets()[("D1", "2")])

    def test_what_cannot_be_done_changes_nothing(self):
        for text, words in (("[1]", "no list"), ("nonsense", "cannot be read"), ('[{"do": "place", "part": "No such part"}]', "Nothing was changed")):
            self.assertFalse(self.page.run_script(self.write(text)))
            self.assertIn(words, self.page.words.text())
        self.assertEqual(self.sheet.symbols, [])


class AsAPerson(Case):
    """What a whole session (scenario elec_session) showed."""

    def chip(self):
        self.page.do("t", sch_ops.place_part, "NE555 SOIC-8", 40 * G, 26 * G, reference="U1", connects=True)
        return lambda number: sch_ops.pin_place(self.page.design, "U1", number)[1:]

    def test_a_net_goes_round_other_pins(self):
        pin = self.chip()
        tool = self.page.net()
        for a, b in (("2", "6"), ("7", "8")):
            tool.press(*pin(a))
            tool.move(*pin(b))
            tool.press(*pin(b))
        nets = self.nets()
        self.assertEqual(nets[("U1", "2")], nets[("U1", "6")])
        self.assertEqual(nets[("U1", "7")], nets[("U1", "8")])
        self.assertEqual(len({nets.get(("U1", n)) for n in "345"} | {nets[("U1", "2")], nets[("U1", "7")]}), 5 if ("U1", "3") in nets else 3)

    def test_a_name_goes_to_the_open_end_and_covers_nothing(self):
        pin = self.chip()
        x, y = pin("3")
        wire = self.page.do("t", sch_ops.wire, [(x, y), (x + 3 * G, y)], connects=True).added[0]
        self.page.canvas.choose([wire.uid])
        self.assertIsNone(self.page._refused("Name", sch_ops.name_net, wire.uid, "A_LONG_NAME", "all", self.page.path))
        label = self.sheet.labels[0]
        self.assertEqual((label.x, label.y, label.angle), (x + 3 * G, y, 0))
        self.assertIn("A_LONG_NAME", self.page.inspector.title.text())
        short = self.page.do("t", sch_ops.wire, [pin("7"), pin("8")], connects=True)
        self.page.do("t", sch_ops.name_net, short.added[0].uid, "BOTH", "all", self.page.path, connects=True)
        box = sch_ops.bounds_of(self.page.design, self.sheet.labels[1])
        body = sch_ops.body_of(self.page.design, self.sheet.symbols[0])
        self.assertFalse(box[0] < body[2] and box[2] > body[0] and box[1] < body[3] and box[3] > body[1], (box, body))

    def test_a_new_command_ends_the_last_message(self):
        self.page.tell("Something went by.")
        self.page.net()
        self.assertIn("Click where the net begins", self.page.words.text())

    def test_the_errors_are_read_whole(self):
        self.chip()
        self.page.show_panel(self.page.errors)
        self.page.check()
        APP.processEvents()
        tree = self.page.errors.tree
        items = [tree.topLevelItem(0).child(n) for n in range(tree.topLevelItem(0).childCount())]
        self.assertFalse(any("~{" in one.text(0) for one in items))
        one = max(items, key=lambda item: len(item.text(0)))
        wide = tree.fontMetrics().horizontalAdvance(one.text(0))
        rect = tree.visualItemRect(one)
        self.assertGreaterEqual(rect.height() * rect.width(), wide * tree.fontMetrics().height())

    def test_one_click_puts_right(self):
        pin = self.chip()
        self.page.do("t", sch_ops.place_part, "+5V", *pin("8"), connects=True)
        self.page.check()
        panel = self.page.errors
        for rule, words, want in (("power_pin_not_driven", "Add Power Flag", None), ("pin_not_connected", "Mark as Unused", None)):
            many = [one for one in self.page.findings if one.rule == rule]
            one = many[0]
            top = panel.tree.topLevelItem(0)
            item = next(top.child(n) for n in range(top.childCount()) if top.child(n).data(0, QtCore.Qt.UserRole) == one.key())
            panel.tree.clearSelection()
            item.setSelected(True)
            self.assertFalse(panel.fix.isHidden())
            self.assertEqual(panel.fix.text(), words)
            panel.fix.click()
            self.assertEqual(len([o for o in self.page.findings if o.rule == rule]), len(many) - 1)
        self.assertEqual(len(self.sheet.no_connects), 1)
        self.assertTrue(panel.fix.isHidden())
        self.page.accept([one.key() for one in self.page.findings])
        self.assertIn("Nothing found", panel.words.text())

    def test_the_first_look_at_the_board_brings_the_parts(self):
        from fission180 import electronics_pcb_ui

        self.chip()
        steps = self.doc.UndoCount
        said = electronics_pcb_ui._first_parts(self.obj)
        self.assertIn("1 part came", said)
        self.assertEqual(self.doc.UndoCount, steps + 1)
        self.assertEqual([one.reference for one in self.page.design.board.footprints], ["U1"])
        self.assertEqual(electronics_pcb_ui._first_parts(self.obj), "")


class SheetNames(Case):
    def test_variables_pages_and_the_list(self):
        with electronics.edit(self.obj, "t") as design:
            design.schematic.top.title.title = "${TITLE} ${REV}"
            design.rules.project["text_variables"] = {"TITLE": "Lamp", "REV": "7"}
            two = sch_ops.add_sheet(design, "A sheet with a really very long name", 60 * G, 20 * G).thing
            one = sch_ops.add_sheet(design, "Supply", 80 * G, 20 * G).thing
            root = netlist.uses(design.schematic)[0].path
            two.pages, one.pages = {root: "3"}, {root: "2"}
        APP.processEvents()
        bar = self.page.sheets_bar
        self.assertEqual([bar.tabs.tabText(n) for n in range(2)], ["Lamp 7", "Supply"])
        self.assertTrue(bar.tabs.tabText(2).endswith("\u2026"))
        self.assertIn("Page 3: A sheet with a really very long name", bar.tabs.tabToolTip(2))
        self.assertEqual([deep for _use, _name, deep in bar.tree()], [0, 1, 1])
        bar.all_entries()[1][1]()
        self.assertEqual(self.page.path, root + "/" + one.uid)
        self.assertEqual(bar.tabs.currentIndex(), 1)
        self.assertEqual(self.page.said("${SHEETNAME} ${#}/${##}"), "Supply 2/3")
        box = bar.rename_inline(0)
        self.assertEqual(box.text(), "${TITLE} ${REV}")


class Drawing(Case):
    def test_every_symbol_has_a_picture(self):
        from fission180 import electronics_sch_draw as sch_draw
        from fission180.ecad import parts

        for one in parts.library().symbols:
            scene = sch_draw.symbol_scene(sch_ops.flat(one, parts.library()))
            self.assertIsNotNone(scene.bounds(), one.name)

    def test_a_table_and_a_text_box_are_drawn(self):
        """What KiCad has and we keep in its own words: on the sheet, and on the board."""
        from fission180 import electronics_pcb_draw, electronics_sch_draw

        cells = " ".join('(table_cell "%s" (at %d 10 0) (size 20 5) (span 1 1) (effects (font (size 1 1))))' % one
                         for one in (("Layer", 10), ("Copper", 30)))
        table = ('(table (column_count 2) (border (external yes) (header yes) (stroke (width 0) (type solid)))'
                 ' (separators (rows yes) (cols yes) (stroke (width 0.1) (type dash))) (cells %s))' % cells)
        kept = m.Graphic("other", [], 0, layer="F.SilkS", text="table", uid="t", extra=[table])
        self.sheet.graphics.append(kept)
        long = "a note that is much longer than its box is wide"
        self.sheet.graphics.append(m.Graphic("textbox", [(0, 0), (20_000_000, 9_000_000)], 0, text=long, uid="n", style=m.TextStyle()))
        shown = electronics_sch_draw.Sheet(self.page.design).items()
        drawn = {one.key: one.prims for one in shown}
        self.assertEqual([one[3] for one in drawn["t"] if one[0] == "text"], ["Layer", "Copper"])
        self.assertEqual(sum(one[0] == "line" for one in drawn["t"]), 2)
        note = next(one for one in drawn["n"] if one[0] == "text")
        self.assertIn("\n", note[3])
        where = sch_ops.bounds_of(self.page.design, kept)
        self.assertEqual([round(one / 1e6) for one in where], [10, 10, 50, 15])
        design = self.page.design
        sch_ops.move(design, ["t"], G, 0)
        self.assertEqual(sch_ops.bounds_of(design, kept)[0] - where[0], G)
        with self.assertRaises(sch_ops.NotPossible):
            sch_ops.turn(design, ["t"])
        sch_ops.paste(design, sch_ops.copy(design, ["t"]), 0, 10 * G)
        self.assertEqual(sch_ops.bounds_of(design, self.sheet.graphics[-1])[1] - where[1], 10 * G)
        self.page.design.board.graphics.append(kept)
        shown = electronics_pcb_draw.Picture(self.page.design.board)._graphic(kept)
        (there,) = shown
        self.assertEqual((there.layer, sum(one[0] == "text" for one in there.prims)), ("F.SilkS", 2))

    def test_a_trial_leaves_the_design_alone(self):
        self.lamp()
        before = self.sheet.to_dict()
        tool = tools.MoveTool(self.page, [self.sheet.symbols[1].uid])
        tool._take(0, 0)
        tool.move(5 * G, 5 * G)
        tool._show()
        tool.right(0, 0)
        tool.middle(0, 0)
        self.assertEqual(self.sheet.to_dict(), before)
        tool.stop()


if __name__ == "__main__":
    unittest.main()
