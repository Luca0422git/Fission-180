# SPDX-License-Identifier: LGPL-2.1-or-later
"""ecad/swap_footprint.py: another footprint in the place of one on the board."""

import pytest
from fission180.ecad import annotate, model, netlist, parts, sch_ops, swap_footprint, sync
from fission180.ecad import board_ops as ops
from fission180.ecad.units import MM


def lamp():
    d = model.new_design("T")
    uid = ops.place_footprint(d, parts.footprint("R_0805"), 20 * MM, 10 * MM, 90, "back", "R1", "330", nets={"1": "A", "2": "B"})[0]
    return d, uid


def test_the_part_stays_where_it_is():
    d, uid = lamp()
    names = [one.name for one in swap_footprint.choices(d, [uid])]
    assert "R_0603" in names and "R_0805" in names and not [n for n in names if "1x03" in n or n.startswith("SOT")]
    before = d.board.footprints[0]
    assert swap_footprint.replace(d, [uid], parts.footprint("R_0603")) == [uid]
    now = d.board.footprints[0]
    assert now is not before and now.name == "R_0603"
    for name in ("uid", "x", "y", "angle", "side", "reference", "value"):
        assert getattr(now, name) == getattr(before, name), name
    assert {pad.number: pad.net for pad in now.pads} == {"1": "A", "2": "B"}
    assert all(one.startswith("B.") for pad in now.pads for one in pad.layers)


def test_other_pins_and_locked_parts():
    d, uid = lamp()
    three = next(one for one in parts.library().footprints if swap_footprint.pins(one) == {"1", "2", "3"})
    with pytest.raises(ops.BoardError, match="R1 has the pins 1, 2; .* has 1, 2, 3"):
        swap_footprint.replace(d, [uid], three)
    d.board.footprints[0].locked = True
    with pytest.raises(ops.BoardError):
        swap_footprint.replace(d, [uid], parts.footprint("R_0603"))
    with pytest.raises(ops.BoardError, match="part first"):
        swap_footprint.replace(d, [ops.add_graphic(d, "line", [(0, 0), (MM, 0)])[0]], parts.footprint("R_0603"))


def test_the_schematic_is_told():
    d = model.new_design("T")
    sch_ops.place_part(d, "Resistor 0805", 0, 0)
    annotate.annotate(d)
    sync.update(d)
    fp = d.board.footprints[0]
    swap_footprint.replace(d, [fp.uid], parts.footprint("R_0603"))
    part = next(iter(netlist.build(d.schematic).parts.values()))
    assert part.footprint.endswith("R_0603")
    assert not sync.board_from_schematic(d)
