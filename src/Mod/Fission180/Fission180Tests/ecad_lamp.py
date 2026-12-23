# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics thin path as one design, for tests: a 2-pin connector, a resistor and an LED, drawn, put on a two-layer
board and routed (one trace on the back, reached through a via). Plain Python."""

from fission180.ecad import board_ops, model, place, sch_ops, sync
from fission180.ecad.units import MM

GRID = 2_540_000
# part, reference, place on the sheet (steps of 2.54 mm), turn: the connector's pins to the right, the LED's anode to the left
PARTS = (("Pin header 1x02", "J1", 20, 24, 180), ("Resistor 0805", "R1", 30, 20, 90), ("LED 0805", "D1", 40, 20, 180))


def pads(design, reference):
    """{pad number: (x, y, net)} of a part on the board."""
    fp = next(one for one in design.board.footprints if one.reference == reference)
    return {pad.number: place.pad_position(fp, pad) + (pad.net,) for pad in fp.pads}


def schematic(name="Lamp"):
    design = model.new_design(name)
    for part, reference, x, y, angle in PARTS:
        sch_ops.place_part(design, part, x * GRID, y * GRID, angle=angle, reference=reference)

    def pin(reference, name):
        return sch_ops.pin_place(design, reference, name)[1:]

    left, right = sorted((pin("R1", "1"), pin("R1", "2")))
    (x, top), (_x, low) = sorted((pin("J1", "1"), pin("J1", "2")), key=lambda p: p[1])
    sch_ops.wire(design, [(x, top), left])
    sch_ops.wire(design, [right, pin("D1", "A")])
    under = low + 2 * GRID
    end = pin("D1", "K")
    sch_ops.wire(design, [(x, low), (x + GRID, low), (x + GRID, under), (end[0] + GRID, under), (end[0] + GRID, end[1]), end])
    sch_ops.power(design, "GND", x + GRID, under)
    return design


def board(design):
    """The board of it: 30 x 20 mm with round corners, placed and routed."""
    sync.follow(design)
    board_ops.set_outline(design, board_ops.rectangle(0, 0, 30 * MM, 20 * MM, 2 * MM))
    for reference, x, y, angle in (("J1", 5, 10, 180), ("R1", 14, 6, 0), ("D1", 23, 10, 90)):
        uid = next(one.uid for one in design.board.footprints if one.reference == reference)
        board_ops.move_to(design, uid, x * MM, y * MM, angle)
    route(design)
    return design


def route(design):
    """Joins each net's pads: GND over the back (a via beside the LED), the others on the front, with 45 degree corners."""
    of = {}
    for reference in ("J1", "R1", "D1"):
        for number, (x, y, net) in pads(design, reference).items():
            of.setdefault(net, []).append((reference, x, y))
    for net, ((_r1, x1, y1), (_r2, x2, y2)) in of.items():
        if net == "GND":
            way = x2 + 2 * MM, y2
            board_ops.add_track(design, [(x2, y2), way], "F.Cu", net=net)
            board_ops.add_via(design, *way, net=net)
            low = 17 * MM
            board_ops.add_track(design, bent([(x1, y1), (x1, low), (way[0], low), way]), "B.Cu", net=net)
        else:
            board_ops.add_track(design, slanted(x1, y1, x2, y2), "F.Cu", net=net)


def slanted(x1, y1, x2, y2):
    """Straight along the longer way, then at 45 degrees."""
    dx, dy = x2 - x1, y2 - y1
    short = min(abs(dx), abs(dy))
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    return [(x1, y1), (x2 - sx * short, y2 - sy * short), (x2, y2)]


def bent(points, cut=MM):
    """The chain with its right-angled corners cut at 45 degrees."""
    out = [points[0]]
    for before, here, after in zip(points, points[1:], points[2:]):
        for other in (before, after):
            dx, dy = other[0] - here[0], other[1] - here[1]
            far = abs(dx) + abs(dy)
            out.append((here[0] + dx * cut // far, here[1] + dy * cut // far))
    return out + [points[-1]]


def lamp():
    return board(schematic())
