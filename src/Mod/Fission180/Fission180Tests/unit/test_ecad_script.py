# SPDX-License-Identifier: LGPL-2.1-or-later
"""Circuits and boards made by lists of operations (ecad/script_sch.py, script_board.py), drawn, placed and routed by
themselves (auto_draw.py, auto_text.py, autoroute.py)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import advice, auto_symbol, auto_text, board_ops, connect, drc, netlist, parts, sch_ops, script, script_board, script_sch, units  # noqa: E402
from fission180.ecad import model as m  # noqa: E402

MM = units.MM


def part(name, ref, nets, **more):
    return dict({"do": "place", "part": name, "ref": ref, "nets": nets}, **more)


LED = [
    part("Pin header 1x02", "J1", {"1": "+5V", "2": "GND"}),
    part("Resistor 0805", "R1", {"1": "+5V", "2": "LED_A"}, value="330"),
    part("LED 0805", "D1", {"A": "LED_A", "K": "GND"}),
]
BLINK = [
    part("Pin header 1x02", "J1", {"1": "+5V", "2": "GND"}),
    part("NE555 SOIC-8", "U1", {"8": "+5V", "4": "+5V", "1": "GND", "2": "TIMING", "6": "TIMING", "7": "DIS", "5": "CV", "3": "OUT"}),
    part("Resistor 0603", "R1", {"1": "+5V", "2": "DIS"}, value="10k"),
    part("Resistor 0603", "R2", {"1": "DIS", "2": "TIMING"}, value="47k"),
    part("Capacitor 0603", "C1", {"1": "TIMING", "2": "GND"}, value="10uF"),
    part("Capacitor 0603", "C2", {"1": "CV", "2": "GND"}, value="10nF"),
    part("Resistor 0603", "R3", {"1": "OUT", "2": "LED"}, value="330"),
    part("LED 0603", "D1", {"A": "LED", "K": "GND"}),
]


def nets_of(design):
    """{short name: {"R1.1"}} of the drawing as it is read again from the drawing alone."""
    return {name.rsplit("/", 1)[-1]: {"%s.%s" % p[:2] for p in pins} for name, pins in netlist.build(design.schematic).nets.items()}


def asked(ops):
    out = {}
    for one in ops:
        for pin, net in one.get("nets", {}).items():
            out.setdefault(net, set()).add((one["ref"], pin))
    return out


def made(ops, name="Test", copper=2):
    design = m.new_design(name, copper)
    script_sch.run(design, ops)
    return design


class Schematic(unittest.TestCase):
    def test_a_circuit_given_as_nets(self):
        design = m.new_design("Lamp")
        report = script_sch.run(design, LED).report()
        want = {"+5V": {"J1.1", "R1.1"}, "LED_A": {"R1.2", "D1.2"}, "GND": {"J1.2", "D1.1"}}
        self.assertEqual(nets_of(design), want)
        self.assertEqual({k: set(v) for k, v in report["nets"].items()}, want)
        self.assertEqual(report["new_on_board"], ["D1", "J1", "R1"])
        self.assertEqual({p.net for fp in design.board.footprints for p in fp.pads}, {"+5V", "GND", "/LED_A"})

    def test_a_bigger_one_is_drawn_without_a_wrong_join(self):
        design = made(BLINK)
        found = nets_of(design)
        for net, pins in asked(BLINK).items():
            self.assertEqual(len(found[net]), len(pins), net)

    def test_connect_and_disconnect(self):
        design = made(LED)
        script_sch.run(design, [{"do": "disconnect", "pins": ["R1.2"]}])
        self.assertNotIn("R1.2", nets_of(design).get("LED_A", set()))
        script_sch.run(design, [{"do": "connect", "pins": ["R1.2", "D1.A"]}, {"do": "name_net", "net": "LED_A", "name": "GLOW"}])
        self.assertEqual(nets_of(design)["GLOW"], {"R1.2", "D1.2"})
        script_sch.run(design, [{"do": "name_net", "net": "GLOW", "name": "LED_A"}])
        self.assertEqual(nets_of(design)["LED_A"], {"R1.2", "D1.2"})

    def test_moving_and_arranging_keep_the_circuit(self):
        design = made(BLINK)
        before = nets_of(design)
        script_sch.run(design, [{"do": "move", "refs": ["U1"], "by": [0, 12.7]}])
        self.assertEqual(nets_of(design), before)
        script_sch.run(design, [{"do": "arrange"}])
        self.assertEqual(nets_of(design), before)

    def test_set_delete_number_text_and_a_sheet(self):
        design = made(LED)
        script_sch.run(design, [
            {"do": "set", "refs": ["R1"], "value": "470", "fields": {"MPN": "X"}, "fitted": False},
            {"do": "delete", "refs": ["D1"]}, {"do": "text", "text": "Lamp", "at": [30, 30]}, {"do": "sheet", "name": "Power"},
            part("Resistor 0805", "R7", {"1": "+5V", "2": "GND"}, sheet="Power"), {"do": "number"}])
        nets = netlist.build(design.schematic)
        self.assertEqual(sorted(nets.parts), ["J1", "R1", "R2"])
        self.assertEqual((nets.parts["R1"].value, nets.parts["R1"].fields["MPN"], nets.parts["R1"].fitted), ("470", "X", False))
        self.assertIn("R2.1", nets_of(design)["+5V"])  # (one net on two sheets)
        self.assertEqual(len(design.schematic.sheets), 2)

    def test_places_count_from_the_boards_zero(self):
        design = made([part("Resistor 0805", "R1", {"1": "A", "2": "GND"})])
        design.link.origin = [100_000_000, 100_000_000]
        report = script_board.run(design, [{"do": "outline", "size": [20, 10]}, {"do": "place", "refs": ["R1"], "at": [5, 4]}]).report()
        self.assertEqual((report["board"]["lower_left"], report["parts"]["R1"][:2]), ([0, 0], [5, 4]))
        self.assertEqual((design.board.footprints[0].x, design.board.footprints[0].y), (105_000_000, 96_000_000))
        self.assertNotIn("outside_the_board", report)

    def test_every_free_pin_marked_as_open(self):
        design = made([part("ATtiny85-20SU", "U1", {"8": "+5V", "4": "GND", "5": "OUT"}), part("Resistor 0805", "R1", {"1": "OUT", "2": "GND"})])
        self.assertEqual(len(script_sch.open_pins(netlist.build(design.schematic))), 5)
        report = script_sch.run(design, [{"do": "no_connect", "refs": ["U1"]}]).report()
        self.assertEqual(report["open_pins"], [])
        script_sch.run(design, [{"do": "no_connect", "refs": ["U1"]}])
        self.assertEqual(sum(len(sheet.no_connects) for sheet in design.schematic.sheets.values()), 5)
        self.refused(design, [{"do": "no_connect", "pins": ["U1.8"]}], "is connected")

    def refused(self, design, ops, *words):
        before = design.to_dict() if hasattr(design, "to_dict") else None
        with self.assertRaises(script.Refused) as caught:
            script_sch.run(design, ops)
        for word in words:
            self.assertIn(word, str(caught.exception))
        del before
        return caught.exception

    def test_swap_and_replace(self):
        design = made(LED)
        report = script_sch.run(design, [{"do": "swap", "pins": ["R1.1", "R1.2"]}]).report()
        self.assertEqual((nets_of(design)["+5V"], nets_of(design)["LED_A"]), ({"J1.1", "R1.2"}, {"R1.1", "D1.2"}))
        self.assertIn("changed places", report["notes"][0])
        fp = next(fp for fp in design.board.footprints if fp.reference == "R1")
        self.assertEqual({pad.number: pad.net.lstrip("/") for pad in fp.pads}, {"1": "LED_A", "2": "+5V"})
        script_sch.run(design, [{"do": "replace", "refs": ["R1"], "part": "Resistor 0603"}])
        self.assertEqual(next(fp for fp in design.board.footprints if fp.reference == "R1").name, "R_0603")
        self.assertEqual(netlist.build(design.schematic).parts["R1"].value, "330")
        for ops, words in (([{"do": "swap", "pins": ["R1.1", "D1.A"]}], "two pins of one part"), ([{"do": "swap", "pins": ["J1.1", "J1.9"]}], "no pin 9")):
            with self.assertRaisesRegex(script.Refused, words):
                script_sch.run(design, ops)

    def test_two_units_change_places(self):
        design = made([{"do": "place", "part": "LM358 SOIC-8", "ref": "U1", "at": [50, 100]}, {"do": "place", "part": "LM358 SOIC-8", "ref": "U1", "unit": 2, "at": [50, 60]},
                       {"do": "label", "net": "X", "pins": ["U1.3"]}, {"do": "label", "net": "Y", "pins": ["U1.5"]}])
        report = script_sch.run(design, [{"do": "swap", "pins": ["U1.3", "U1.5"]}]).report()
        self.assertEqual((nets_of(design)["X"], nets_of(design)["Y"]), ({"U1.5"}, {"U1.3"}))
        self.assertIn("units 1 and 2", report["notes"][0])
        with self.assertRaisesRegex(script.Refused, "do the same"):
            script_sch.run(design, [{"do": "swap", "pins": ["U1.3", "U1.8"]}])

    def test_buses_and_breakouts(self):
        design = made([])
        script_sch.run(design, [{"do": "bus", "points": [[100, 150], [100, 100]], "net": "D[0..3]"}, {"do": "breakout", "at": [100, 140]}])
        sheet = design.schematic.sheets[design.schematic.root]
        self.assertEqual((sum(w.bus for w in sheet.wires), len(sheet.entries)), (1, 4))
        self.assertEqual({one.text for one in sheet.labels}, {"D[0..3]", "D0", "D1", "D2", "D3"})
        design = made([{"do": "place", "part": "NE555 SOIC-8", "ref": "U1"}])
        report = script_sch.run(design, [{"do": "breakout", "refs": ["U1"]}]).report()
        self.assertEqual((report["open_pins"], "U1_OUT" in nets_of(design)), ([], True))
        with self.assertRaisesRegex(script.Refused, "no bus at 5, 5"):
            script_sch.run(design, [{"do": "breakout", "at": [5, 5]}])

    def test_wires_shapes_and_sheets_that_are_there(self):
        design = made([])
        sheet = design.schematic.sheets[design.schematic.root]
        G = 1.27
        script_sch.run(design, [{"do": "wire", "points": [[20 * G, 40 * G], [40 * G, 40 * G], [40 * G, 20 * G]]}])
        self.assertEqual(len(sheet.wires), 2)
        script_sch.run(design, [{"do": "miter", "at": [40 * G, 40 * G]}])
        self.assertEqual(len(sheet.wires), 3)
        script_sch.run(design, [{"do": "miter", "at": [39 * G, 39 * G]}])
        self.assertEqual(len(sheet.wires), 2)
        script_sch.run(design, [{"do": "split", "points": [[30 * G, 40 * G], [30 * G, 46 * G]]}])
        self.assertGreater(len(sheet.wires), 2)
        script_sch.run(design, [{"do": "optimize"}, {"do": "draw", "shape": "rect", "points": [[50, 50], [70, 60]]}, {"do": "draw", "shape": "line", "points": [[50, 50], [70, 60]]}])
        self.assertEqual([one.kind for one in sheet.graphics], ["rect", "polyline"])
        count = len(sheet.wires)
        script_sch.run(design, [{"do": "delete", "at": [40 * G, 25 * G]}, {"do": "sheet", "name": "Power"}, {"do": "sheet", "sheet": "Power", "name": "Supply"}])
        self.assertEqual((len(sheet.wires), sheet.sheets[0].name), (count - 1, "Supply"))
        script_sch.run(design, [{"do": "delete", "sheet": "Supply"}])
        self.assertEqual((len(design.schematic.sheets), sheet.sheets), (1, []))
        with self.assertRaisesRegex(script.Refused, "first sheet"):
            script_sch.run(design, [{"do": "delete", "sheet": "/"}])
        with self.assertRaisesRegex(script.Refused, "no wire, name"):
            script_sch.run(design, [{"do": "delete", "at": [5, 5]}])

    def test_a_part_left_out_of_the_simulation(self):
        design = made(LED)
        script_sch.run(design, [{"do": "set", "refs": ["R1"], "fields": {"Sim.Device": "-"}}])
        self.assertFalse(sch_ops.symbol_called(design, "R1")[0][2].in_simulation)
        script_sch.run(design, [{"do": "set", "refs": ["R1"], "fields": {"Sim.Device": "R"}}])
        self.assertTrue(sch_ops.symbol_called(design, "R1")[0][2].in_simulation)

    def test_refusals_say_what_there_is(self):
        design = made(LED)
        self.assertEqual(self.refused(design, [{"do": "text", "text": "a", "at": [5, 5]}, {"do": "move", "refs": ["R9"], "by": [1, 1]}],
                                      "R9", "R1").at, 1)
        self.refused(design, [{"do": "connect", "pins": ["D1.Q", "R1.1"]}], "Q")
        self.refused(design, [{"do": "connect", "pins": ["J1.1", "D1.A"]}], "+5V", "LED_A")
        self.refused(design, [part("Resistor 0805", "R1", {})], "R1")


class Board(unittest.TestCase):
    def setUp(self):
        self.design = made(LED)

    def run_(self, *ops):
        return script_board.run(self.design, list(ops)).report()

    def refused(self, *ops):
        with self.assertRaises(script.Refused) as caught:
            self.run_(*ops)
        return str(caught.exception)

    def test_the_board_is_y_up(self):
        report = self.run_({"do": "outline", "size": [40, 25], "radius": 2}, {"do": "place", "refs": ["J1"], "at": [4, 12.5], "angle": 90})
        self.assertEqual(report["board"], {"size": [40, 25], "lower_left": [0, 0]})
        self.assertEqual(report["parts"]["J1"], [4, 12.5, 90])
        fp = board_ops.footprint(self.design, "J1")
        self.assertEqual((fp.x, fp.y), (4 * MM, -12_500_000))
        self.assertIn("R1", report["outside_the_board"])

    def test_a_board_from_nothing(self):
        report = self.run_({"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"})
        self.assertTrue(report["not_routed"].startswith("nothing"), report)
        self.assertEqual([f.text for f in drc.check(self.design)], [])

    def test_points_with_a_via(self):
        self.run_({"do": "outline", "size": [40, 25]})
        report = self.run_({"do": "route", "net": "GND", "points": [[4, 12], [10, 12], [12, 14, "B.Cu"], [15, 14]]})
        self.assertEqual((report["routed"]["tracks"], report["routed"]["vias"]), (3, 1))
        self.assertEqual({t.layer for t in self.design.board.tracks}, {"F.Cu", "B.Cu"})
        self.run_({"do": "unroute", "net": "GND"})
        self.assertEqual((self.design.board.tracks, self.design.board.vias), ([], []))

    def test_the_other_operations(self):
        self.run_({"do": "outline", "size": [40, 25]}, {"do": "hole", "at": [36, 3], "diameter": 3.2}, {"do": "cutout", "diameter": 3, "at": [30, 20]},
                  {"do": "layers", "count": 4}, {"do": "rules", "clearance": 0.15}, {"do": "lock", "refs": ["J1"]},
                  {"do": "net_class", "name": "Power", "nets": ["+5V"], "width": 0.6}, {"do": "text", "text": "HI", "at": [20, 2]},
                  {"do": "keepout", "points": [[1, 1], [5, 1], [5, 5]]})
        board, rules = self.design.board, self.design.rules
        self.assertEqual((board.copper, rules.clearance), (["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], 150_000))
        self.assertEqual(next(c for c in rules.classes if c.name == "Power").track, 600_000)
        self.run_({"do": "delete", "at": [36, 3]})
        self.assertFalse(any(fp.board_only for fp in board.footprints))

    def test_refusals(self):
        self.assertIn("R1", self.refused({"do": "place", "refs": ["R9"], "at": [1, 1]}))
        self.assertIn("one net", self.refused({"do": "route", "from": "J1.1", "to": "J1.2"}))
        self.assertIn("no net", self.refused({"do": "pour", "net": "VCC"}))
        self.assertIn("outline", self.refused({"do": "autoroute"}))
        self.assertIn("nothing at", self.refused({"do": "delete", "at": [300, 300]}))


    def test_traces_that_are_there(self):
        """slice, split, miter, optimize, unroute at a place, a net's fanout."""
        board = self.design.board
        self.run_({"do": "outline", "size": [60, 40]}, {"do": "route", "net": "GND", "points": [[40, 5], [50, 5], [50, 15]]})
        self.run_({"do": "split", "at": [45, 5]})
        self.assertEqual(len(board.tracks), 3)
        report = self.run_({"do": "optimize", "nets": ["GND"]})
        self.assertEqual((len(board.tracks), report["notes"][0].split()[0]), (2, "1"))
        self.run_({"do": "miter", "at": [50, 5], "radius": 2})
        self.assertEqual((len(board.tracks), [t.mid for t in board.tracks if t.mid]), (3, []))
        self.run_({"do": "slice", "points": [[44, 0], [44, 10]], "width": 1})
        ends = sorted({script_board.told(self.design, x, y)[0] for t in board.tracks for x, y in ((t.x1, t.y1), (t.x2, t.y2))})
        self.assertEqual(ends[:3], [40, 43.5, 44.5])
        self.run_({"do": "unroute", "at": [50, 10]})
        self.assertEqual(len(board.tracks), 1)
        self.run_({"do": "route", "net": "GND", "points": [[40, 25], [50, 25], [50, 35]]}, {"do": "miter", "at": [50, 25], "way": "round"})
        self.assertEqual(sum(bool(t.mid) for t in board.tracks), 1)
        self.assertIn("no trace at 1, 1", self.refused({"do": "split", "at": [1, 1]}))
        self.assertIn("crosses no trace", self.refused({"do": "slice", "points": [[1, 1], [2, 2]]}))
        self.run_({"do": "arrange"}, {"do": "unroute", "everything": True}, {"do": "fanout", "net": "LED_A"})
        self.assertEqual({v.net.lstrip("/") for v in board.vias}, {"LED_A"})

    def test_locks_shapes_and_stitching(self):
        board = self.design.board
        self.run_({"do": "outline", "size": [60, 40]}, {"do": "arrange"}, {"do": "route", "net": "GND", "points": [[40, 5], [50, 5]]},
                  {"do": "lock", "nets": ["GND"]}, {"do": "lock", "everything": True})
        self.assertTrue(all(one.locked for one in board.footprints + board.tracks))
        self.run_({"do": "lock", "everything": True, "nets": ["GND"], "on": False}, {"do": "unroute", "everything": True})
        self.assertFalse(any(one.locked for one in board.footprints) or board.tracks)
        report = self.run_({"do": "pour", "net": "GND", "layers": ["F.Cu", "B.Cu"]}, {"do": "stitch", "net": "GND", "pitch": 5})
        self.assertGreater(len(board.vias), 20)
        self.assertIn("%d vias join the pours of GND" % len(board.vias), report["notes"][0])
        self.assertEqual([f.text for f in drc.check(self.design) if f.severity == "error" and f.rule != "unconnected_items"], [])
        count = len(board.graphics)
        self.run_({"do": "draw", "shape": "line", "points": [[1, 1], [5, 1], [5, 5]], "width": 0.3}, {"do": "draw", "shape": "rect", "points": [[1, 10], [5, 12]], "fill": True},
                  {"do": "draw", "shape": "circle", "points": [[10, 30], [12, 30]], "layer": "Dwgs.User"}, {"do": "draw", "shape": "arc", "points": [[1, 30], [3, 32], [5, 30]]},
                  {"do": "draw", "shape": "poly", "points": [[50, 30], [55, 30], [55, 35]]})
        made_ = board.graphics[count:]
        self.assertEqual([g.kind for g in made_], ["polyline", "rect", "circle", "arc", "poly"])
        self.assertEqual((made_[0].width, made_[1].fill, made_[2].layer, made_[0].points[0]), (300_000, "solid", "Dwgs.User", (MM, -MM)))
        self.assertIn("outline", self.refused({"do": "draw", "shape": "line", "points": [[1, 1], [5, 1]], "layer": "Edge.Cuts"}))
        self.assertIn("arc needs 3 points", self.refused({"do": "draw", "shape": "arc", "points": [[1, 1], [5, 1]]}))


class Routing(unittest.TestCase):
    def test_a_small_board_keeps_every_rule(self):
        design = made(BLINK)
        report = script_board.run(design, [{"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}, {"do": "autoroute"}]).report()
        self.assertTrue(report["not_routed"].startswith("nothing"), report)
        self.assertEqual([f.text for f in drc.check(design)], [])
        self.assertEqual(connect.Connections(design.board).open_count, 0)

    def test_a_dimension_a_fanout_and_another_footprint(self):
        design = made(LED)
        report = script_board.run(design, [
            {"do": "outline", "size": [40, 20]}, {"do": "arrange"}, {"do": "replace", "refs": ["R1"], "footprint": "R_0603"},
            {"do": "fanout", "refs": ["R1"]}, {"do": "dimension", "points": [[0, 0], [40, 0]], "at": [0, -3], "way": "horizontal"}]).report()
        self.assertEqual(board_ops.footprint(design, "R1").name, "R_0603")
        self.assertEqual(len(design.board.vias), 2)
        self.assertIn("40.00 mm", design.board.graphics[-1].extra[0])
        self.assertTrue(any("via" in one for one in report["notes"]), report)
        with self.assertRaisesRegex(ValueError, "same pins"):
            script_board.run(design, [{"do": "replace", "refs": ["R1"], "footprint": "SOT-23"}])

    def test_a_pair(self):
        design = made(LED)
        script_board.run(design, [{"do": "outline", "size": [40, 20]}])
        for name, x in (("R8", 8), ("R9", 32)):
            board_ops.place_footprint(design, parts.footprint("R_0805"), *script_board.spot(design, (x, 5)), 90, reference=name, nets={"1": "D+", "2": "D-"})
        report = script_board.run(design, [{"do": "route_pair", "from": "R8.1", "to": "R9.1"}]).report()
        self.assertEqual({one.net for one in design.board.tracks}, {"D+", "D-"})
        self.assertIn("skew", report["notes"][0])
        with self.assertRaisesRegex(ValueError, "same signal"):
            script_board.run(design, [{"do": "route_pair", "from": "R8.1", "to": "R9.2"}])
        script_board.run(design, [{"do": "unroute", "everything": True}])
        report = script_board.run(design, [{"do": "route_pair", "from": "R8.1", "to": "R9.1", "points": [[16, 5], [24, 5, "F.Cu"]]}]).report()
        self.assertEqual(len(design.board.vias), 4)
        self.assertIn("4 vias", report["notes"][0])
        self.assertFalse([f.text for f in drc.check(design) if f.severity == "error" and f.rule != "unconnected_items"])

    def test_what_has_no_way_is_told(self):
        design = made(LED)
        script_board.run(design, [{"do": "outline", "size": [40, 20]}, {"do": "place", "refs": ["J1"], "at": [5, 10]},
                                  {"do": "place", "refs": ["R1"], "at": [30, 10]}, {"do": "place", "refs": ["D1"], "at": [35, 10]},
                                  {"do": "keepout", "points": [[15, -1], [17, -1], [17, 21], [15, 21]]}])
        report = script_board.run(design, [{"do": "autoroute"}]).report()
        self.assertEqual(sorted(one.split(":")[0] for one in report["not_routed"]), ["+5V", "GND"])
        self.assertIn("Could not route", report["notes"][0])
        self.assertFalse([f for f in drc.check(design) if f.severity == "error" and f.rule != "unconnected_items"])


class Pieces(unittest.TestCase):
    def test_a_box_with_pins(self):
        pins = [{"number": "1", "name": "IN", "kind": "input"}, {"number": "2", "name": "GND", "kind": "power_in"},
                {"number": "3", "name": "OUT", "kind": "output"}, {"number": "4", "name": "VCC", "kind": "power_in"}]
        symbol = auto_symbol.box("AMP", pins)
        at = {p.name: (p.x, p.y) for p in symbol.pins}
        self.assertLess(at["IN"][0], 0)
        self.assertGreater(at["OUT"][0], 0)
        self.assertGreater(at["VCC"][1], at["IN"][1])  # (y up in a symbol)
        self.assertLess(at["GND"][1], at["IN"][1])
        self.assertTrue(all(v % 1_270_000 == 0 for spot in at.values() for v in spot))
        with self.assertRaises(ValueError):
            auto_symbol.box("AMP", pins + pins[:1])

    def test_names_find_a_free_place(self):
        design = made(LED)
        script_board.run(design, [{"do": "outline", "size": [30, 20]}, {"do": "place", "refs": ["R1"], "at": [10, 10]},
                                  {"do": "place", "refs": ["D1"], "at": [10, 12.2]}, {"do": "place", "refs": ["J1"], "at": [3, 10]}])
        auto_text.arrange(design)
        self.assertEqual([f.text for f in drc.check(design) if f.rule.startswith("silk")], [])

    def test_there_is_advice_for_every_usual_finding(self):
        for rule, level in drc.SEVERITIES.items():
            if level == "error" and "pair" not in rule and rule not in (
                    "length_out_of_range", "skew_out_of_range", "too_many_vias", "microvia_drill_out_of_range", "padstack_invalid",
                    "malformed_courtyard", "item_on_disabled_layer", "text_on_edge_cuts", "unresolved_variable"):
                self.assertTrue(advice.words(rule), rule)


if __name__ == "__main__":
    unittest.main()
