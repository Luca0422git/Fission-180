# SPDX-License-Identifier: LGPL-2.1-or-later
"""Places nobody gave: ecad/auto_layout.py (a readable schematic) and ecad/auto_place.py (a first board).

    cd src/Mod/Fission180 && python3 -m pytest -p no:cacheprovider Fission180Tests/unit/test_ecad_auto.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from fission180.ecad import auto_layout as layout  # noqa: E402
from fission180.ecad import auto_place, model, place  # noqa: E402
from fission180.ecad.units import MM, nm  # noqa: E402


def pin(number, x, y, angle, length=2.54):
    return model.Pin(number=number, x=nm(x), y=nm(y), angle=angle, length=nm(length))


def symbol(name, pins, box):
    a, b, c, d = (nm(v) for v in box)
    return model.Symbol(name=name, pins=pins, graphics=[model.Graphic(kind="rect", points=[(a, b), (c, d)])])


R = symbol("R", [pin("1", 0, 3.81, 270, 1.27), pin("2", 0, -3.81, 90, 1.27)], (-1.016, -2.54, 1.016, 2.54))
LED = symbol("LED", [pin("1", -3.81, 0, 0), pin("2", 3.81, 0, 180)], (-1.27, -1.27, 1.27, 1.27))
CONN = symbol("J", [pin("1", -5.08, 0, 0, 3.81), pin("2", -5.08, -2.54, 0, 3.81)], (-1.27, -3.81, 1.27, 1.27))
CHIP = symbol(
    "555",
    [pin("2", -12.7, 5.08, 0), pin("4", -12.7, -5.08, 0), pin("5", -12.7, 0, 0), pin("3", 12.7, 5.08, 180),
     pin("7", 12.7, 0, 180), pin("6", 12.7, -5.08, 180), pin("8", 0, 10.16, 270), pin("1", 0, -10.16, 90)],
    (-10.16, -7.62, 10.16, 7.62))  # fmt: skip
BLINKER = {
    "VCC": [("U1", "8"), ("U1", "4"), ("R1", "1"), ("C3", "1"), ("J1", "1")],
    "GND": [("U1", "1"), ("C1", "2"), ("C2", "2"), ("C3", "2"), ("D1", "1"), ("J1", "2")],
    "DIS": [("U1", "7"), ("R1", "2"), ("R2", "1")],
    "THR": [("U1", "6"), ("U1", "2"), ("R2", "2"), ("C1", "1")],
    "CV": [("U1", "5"), ("C2", "1")],
    "OUT": [("U1", "3"), ("R3", "1")],
    "L": [("R3", "2"), ("D1", "2")],
}
PARTS = {"U1": CHIP, "R1": R, "R2": R, "R3": R, "C1": R, "C2": R, "C3": R, "D1": LED, "J1": CONN}


def stand(sym, at):
    x, y, angle, mirror = at
    one = model.SheetSymbol(x=x, y=y, angle=angle, mirror=mirror)
    matrix = place.symbol_matrix(one)
    corners = [place.apply(matrix, a, b) for a in layout.body_box(sym)[::2] for b in layout.body_box(sym)[1::2]]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    pins = {}
    for p, px, py in place.pins_of(one, sym):
        c, s = place.cos_sin(p.angle)
        qx, qy = place.apply(matrix, int(p.x + c * p.length), int(p.y + s * p.length))
        pins[p.number] = (px, py, (px > qx) - (px < qx), (py > qy) - (py < qy))
    return (min(xs), min(ys), max(xs), max(ys)), pins


def meet(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


class Names(unittest.TestCase):
    def test_which_nets_go_up_and_down(self):
        for net in ("GND", "AGND", "GNDA", "VSS", "0V", "-12V", "PGND"):
            self.assertTrue(layout.is_ground(net), net)
            self.assertFalse(layout.is_supply(net), net)
        for net in ("+5V", "VCC", "VDD", "+3V3", "VBUS", "3V3", "VIN"):
            self.assertTrue(layout.is_supply(net), net)
        for net in ("OUT", "SDA", "VOLUME", "", "LEDGND_X9"):
            self.assertFalse(layout.is_supply(net) or layout.is_ground(net), net)


class Schematic(unittest.TestCase):
    def arranged(self, parts, nets, held=None):
        held = held or {}
        blocks = [layout.block_of(k, s, at=held.get(k)) for k, s in parts.items()]
        places = layout.arrange(blocks, nets)
        self.assertEqual(set(places), set(parts) - set(held))
        return {k: stand(parts[k], at) for k, at in dict(held, **places).items()}, places

    def test_a_blinker_reads_well(self):
        stands, places = self.arranged(PARTS, BLINKER)
        keys = list(stands)
        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                self.assertFalse(meet(stands[a][0], stands[b][0]), (a, b))
        for key, (_box, pins) in stands.items():
            for number, (x, y, dx, dy) in pins.items():
                self.assertEqual((x % layout.G, y % layout.G), (0, 0), key)
                net = next((n for n, those in BLINKER.items() if (key, number) in those), "")
                if len(pins) == 2 and key != "J1" and net in ("VCC", "GND"):
                    self.assertEqual((dx, dy), (0, 1 if net == "GND" else -1), (key, number))
        xs = [b[0][2] for b in stands.values()] + [b[0][3] for b in stands.values()]
        self.assertTrue(all(0 < v < 297 * MM for v in xs))
        blocks = [layout.block_of(k, s) for k, s in PARTS.items()]
        self.assertEqual(layout.arrange(blocks, BLINKER), places)  # (the same again)

    def test_what_stands_stays(self):
        held = {"U1": (100 * layout.G, 80 * layout.G, 0, "")}
        _stands, places = self.arranged({"U1": CHIP, "R3": R}, {"OUT": BLINKER["OUT"]}, held)
        x, y, angle, _m = places["R3"]
        self.assertIn(angle, (90, 270))  # (in line with pin 3)
        self.assertEqual(y, 80 * layout.G - nm(5.08))
        self.assertGreater(x, 100 * layout.G + nm(12.7))

    def test_supplies_only_stand_in_a_row(self):
        parts = {"C%d" % n: R for n in range(1, 6)}
        nets = {"+5V": [(k, "1") for k in parts], "GND": [(k, "2") for k in parts]}
        _stands, places = self.arranged(parts, nets)
        self.assertEqual(len({at[1] for at in places.values()}), 1)
        self.assertEqual(len({at[0] for at in places.values()}), 5)

    def test_nothing_to_do(self):
        self.assertEqual(layout.arrange([], {}), {})
        self.assertEqual(layout.arrange([layout.block_of("R1", R, at=(0, 0, 0, ""))], {}), {})
        lone = layout.arrange([layout.block_of("X", model.Symbol(name="empty"))], {})
        self.assertEqual(len(lone), 1)


class Wires(unittest.TestCase):
    G = layout.G

    def test_straight_when_it_can_be(self):
        r = layout.Router([], {(0, 0): (1, 0, "a"), (10 * self.G, 0): (-1, 0, "b")})
        self.assertEqual(r.route((0, 0), "a", "b"), [(0, 0), (10 * self.G, 0)])

    def test_round_a_symbol_and_out_of_the_pin(self):
        g = self.G
        box = (4 * g, -3 * g, 6 * g, 3 * g)
        r = layout.Router([box], {(0, 0): (1, 0, "a"), (10 * g, 0): (-1, 0, "b")})
        points = r.route((0, 0), "a", "b")
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            self.assertTrue(ax == bx or ay == by)
            self.assertFalse(meet((min(ax, bx), min(ay, by), max(ax, bx) + 1, max(ay, by) + 1), box))
        self.assertEqual(points[0][1], points[1][1])
        self.assertFalse(points[-2][0] > points[-1][0] and points[-2][1] == 0)  # (not through the other symbol)

    def test_never_over_another_pin_or_along_another_wire(self):
        g = self.G
        pins = {(0, 0): (1, 0, "a"), (10 * g, 0): (-1, 0, "b"), (5 * g, 0): (0, 1, "c")}
        r = layout.Router([], pins, [((3 * g, -g), (3 * g, 8 * g), "d")])
        points = r.route((0, 0), "a", "b")
        self.assertNotEqual(len(points), 2)
        on = {(x, y) for (ax, ay), (bx, by) in zip(points, points[1:])
              for x in range(min(ax, bx), max(ax, bx) + 1, g) for y in range(min(ay, by), max(ay, by) + 1, g)}  # fmt: skip
        self.assertNotIn((5 * g, 0), on)
        self.assertNotIn((3 * g, -g), on)

    def test_joins_the_wire_of_its_net(self):
        g = self.G
        pins = {(0, 0): (0, -1, "a"), (-10 * g, -6 * g): (1, 0, "n"), (10 * g, -6 * g): (-1, 0, "n")}
        r = layout.Router([], pins, [((-10 * g, -6 * g), (10 * g, -6 * g), "n")])
        self.assertEqual(r.route((0, 0), "a", "n"), [(0, 0), (0, -6 * g)])

    def test_no_wire_crosses_where_a_label_holds_its_net(self):
        # (a label on a crossing names both wires: the drawing of two transistors that switch each other off was refused)
        g = self.G
        r = layout.Router([], {(0, 0): (1, 0, "a"), (10 * g, 0): (-1, 0, "b")}, [((5 * g, -5 * g), (5 * g, 5 * g), "c")])
        self.assertEqual(r.route((0, 0), "a", "b"), [(0, 0), (10 * g, 0)])
        r.names.append(((5 * g, 0), "c"))
        points = r.route((0, 0), "a", "b")
        self.assertFalse(any(ay == by == 0 and min(ax, bx) <= 5 * g <= max(ax, bx) for (ax, ay), (bx, by) in zip(points, points[1:])))

    def test_no_way(self):
        g = self.G
        walls = [(-3 * g, -3 * g, 3 * g, -2 * g), (-3 * g, 2 * g, 3 * g, 3 * g), (-3 * g, -3 * g, -2 * g, 3 * g),
                 (2 * g, -3 * g, 3 * g, 3 * g)]  # fmt: skip
        r = layout.Router(walls, {(0, 0): (1, 0, "a"), (10 * g, 0): (-1, 0, "b")})
        self.assertIsNone(r.route((0, 0), "a", "b"))
        self.assertIsNone(r.route((0, 0), "a", "nobody"))


def package(reference, pads, wide, high, kind="smd"):
    made = model.BoardFootprint(name=reference)
    model.set_field(made, "Reference", reference)
    for n, (x, y, net) in enumerate(pads):
        made.pads.append(model.Pad(number=str(n + 1), kind=kind, x=nm(x), y=nm(y), width=MM, height=MM, net=net))
    a, b = nm(wide / 2), nm(high / 2)
    made.graphics = [model.Graphic(kind="rect", layer="F.CrtYd", points=[(-a, -b), (a, b)])]
    return made


def two(reference, a, b):
    return package(reference, [(-1, 0, a), (1, 0, b)], 3.4, 1.9)


class Board(unittest.TestCase):
    def check(self, board, found, rings=None):
        x1, y1, x2, y2 = found.outline or (rings[0][0] + rings[0][2])
        boxes = []
        for f in board.footprints:
            if f.uid in found.places:
                f.x, f.y, f.angle = found.places[f.uid]
            boxes.append((f, auto_place._Part(f, True).here()))
        for i, (f, a) in enumerate(boxes):
            self.assertTrue(x1 < a[0] and y1 < a[1] and a[2] < x2 and a[3] < y2, f.reference)
            for g, b in boxes[i + 1 :]:
                self.assertFalse(meet(a, b), (f.reference, g.reference))
        return {f.reference: a for f, a in boxes}

    def parts(self):
        return [two("R1", "A", "B"), two("D1", "C", "B"), package("J1", [(0, -1.27, "A"), (0, 1.27, "C")], 3.6, 6, "thru")]

    def test_a_board_that_fits(self):
        board = model.Board(footprints=self.parts())
        found = auto_place.propose(board)
        self.assertEqual(found.crowded, [])
        self.assertTrue(all(v % MM == 0 for v in found.outline))
        self.assertLess(found.airwires, 14 * MM)
        self.check(board, found)
        again = auto_place.propose(model.Board(footprints=board.footprints))
        self.assertEqual(again.outline, found.outline)  # (the same again)

    def test_the_connector_goes_to_the_edge(self):
        rings = [[(0, 0), (60 * MM, 0), (60 * MM, 40 * MM), (0, 40 * MM)]]
        board = model.Board(footprints=self.parts())
        found = auto_place.propose(board, rings=rings)
        self.assertIsNone(found.outline)
        a = self.check(board, found, rings)["J1"]
        self.assertLess(min(a[0], a[1], 60 * MM - a[2], 40 * MM - a[3]), 1.6 * MM)

    def test_a_plug_gets_in(self):
        """A USB socket opens over the board's edge, its front in line with it, whatever the way it is turned."""
        shape = [model.Graphic("rect", [(-4_500_000, -3_700_000), (4_500_000, 3_700_000)], layer="F.Fab")]
        for size in (None, (60, 40)):
            socket = package("J1", [(-3, -4, "VBUS"), (0, -4, "GND"), (3, -4, "D")], 11, 9.4)
            socket.name, socket.graphics = "Any:USB_C_Receptacle_X", socket.graphics + shape
            board = model.Board(footprints=[socket, two("R1", "VBUS", "A"), two("R2", "A", "GND"), two("R3", "D", "A")])
            ring = size and [[(0, 0), (size[0] * MM, 0), (size[0] * MM, size[1] * MM), (0, size[1] * MM), (0, 0)]]
            found = auto_place.propose(board, None, ring)
            left, top, right, bottom = found.outline or (0, 0, *ring[0][2])
            x, y, angle = found.places[socket.uid]
            far = {0: bottom - y, 90: right - x, 180: y - top, 270: x - left}[angle]  # (counter-clockwise: down, right, up, left)
            self.assertEqual(far, 3_700_000 + auto_place.INSIDE, (angle, size))

    def test_parts_stand_in_the_middle_of_a_roomy_board(self):
        parts = [two("R%d" % n, "A%d" % n, "A%d" % (n + 1)) for n in range(4)]
        found = auto_place.propose(model.Board(footprints=parts), None, [[(0, 0), (80 * MM, 0), (80 * MM, 60 * MM), (0, 60 * MM)]])
        xs, ys = [p[0] for p in found.places.values()], [p[1] for p in found.places.values()]
        self.assertLess(abs((min(xs) + max(xs)) / 2 - 40 * MM) + abs((min(ys) + max(ys)) / 2 - 30 * MM), 3 * MM)

    def test_locked_ones_stay_and_holes_go_to_the_corners(self):
        rings = [[(0, 0), (50 * MM, 0), (50 * MM, 30 * MM), (0, 30 * MM)]]
        held = two("R9", "A", "C")
        held.x, held.y, held.locked = 25 * MM, 15 * MM, True
        holes = [package("H%d" % n, [(0, 0, "")], 6, 6, "npth") for n in range(1, 5)]
        board = model.Board(footprints=self.parts() + [held] + holes)
        found = auto_place.propose(board, rings=rings)
        self.assertNotIn(held.uid, found.places)
        boxes = self.check(board, found, rings)
        corners = {(a[0] < 25 * MM, a[1] < 15 * MM) for r, a in boxes.items() if r[0] == "H"}
        self.assertEqual(len(corners), 4)

    def test_too_small_a_board_is_said(self):
        rings = [[(0, 0), (5 * MM, 0), (5 * MM, 5 * MM), (0, 5 * MM)]]
        found = auto_place.propose(model.Board(footprints=self.parts()), rings=rings)
        self.assertTrue(found.crowded)

    def test_a_board_with_a_cut_out(self):
        outer = [(0, 0), (40 * MM, 0), (40 * MM, 20 * MM), (20 * MM, 20 * MM), (20 * MM, 40 * MM), (0, 40 * MM)]
        hole = [(5 * MM, 5 * MM), (15 * MM, 5 * MM), (15 * MM, 15 * MM), (5 * MM, 15 * MM)]
        board = model.Board(footprints=self.parts())
        found = auto_place.propose(board, rings=[outer, hole])
        self.assertEqual(found.crowded, [])
        for f in board.footprints:
            f.x, f.y, f.angle = found.places[f.uid]
            a = auto_place._Part(f, True).here()
            self.assertFalse(meet(a, (5 * MM, 5 * MM, 15 * MM, 15 * MM)))
            self.assertFalse(meet(a, (20 * MM, 20 * MM, 40 * MM, 40 * MM)))

    def test_nothing(self):
        self.assertEqual(auto_place.propose(model.Board()).places, {})


if __name__ == "__main__":
    unittest.main()
