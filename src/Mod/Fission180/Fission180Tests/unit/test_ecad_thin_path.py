# SPDX-License-Identifier: LGPL-2.1-or-later
"""From a schematic to the files a board house takes: connector, resistor, LED (docs/fission180/dev/briefs/electronics.md)."""

import re

from Fission180Tests import ecad_lamp
from fission180.ecad import connect, drc, fab, netlist, store
from fission180.ecad.units import MM

NETS = {  # (turned by 180 degrees, the connector has its pin 2 on top; the resistor's pin 1 is at the left)
    frozenset({("J1", "2"), ("R1", "1")}),
    frozenset({("R1", "2"), ("D1", "2")}),
    frozenset({("D1", "1"), ("J1", "1")}),
}


def test_the_schematic_joins_what_was_joined():
    nets = netlist.build(ecad_lamp.schematic().schematic)
    assert {frozenset((pin[0], pin[1]) for pin in net if not pin[0].startswith("#")) for net in nets.nets.values()} == NETS
    assert "GND" in nets.nets


def test_the_board_has_the_same_nets_and_nothing_open():
    design = ecad_lamp.lamp()
    of = {}
    for reference in ("J1", "R1", "D1"):
        for number, (_x, _y, net) in ecad_lamp.pads(design, reference).items():
            of.setdefault(net, set()).add((reference, number))
    assert set(map(frozenset, of.values())) == NETS
    assert connect.Connections(design.board).open_count == 0
    design.board.tracks.clear()
    design.board.vias.clear()
    assert connect.Connections(design.board).open_count == 3


def test_the_rules_hold():
    found = [one for one in drc.check(ecad_lamp.lamp()) if one.severity == "error"]
    assert not found, [one.text for one in found]


def test_the_files(tmp_path):
    design = ecad_lamp.lamp()
    before = store.dump(design)
    report = fab.write_all(design, str(tmp_path))
    assert not report.problems and report.open_connections == 0
    texts = {one.name: one.read_text(errors="replace") for one in tmp_path.iterdir() if one.suffix != ".zip"}
    front = next(text for name, text in texts.items() if "F_Cu" in name or name.endswith(".gtl"))
    assert front.rstrip().endswith("M02*") and "%FSLAX46Y46*%" in front
    # six pads, one via on the front; the two holes of the connector and the via are drilled
    assert len(re.findall(r"D03\*", front)) == 7
    holes = "".join(text for name, text in texts.items() if name.lower().endswith((".drl", ".xln", ".txt")) and "M48" in text)
    assert len(re.findall(r"^X[-\d.]+Y[-\d.]+$", holes, re.M)) == 3
    assert report.zip and dict(report.summary)
    assert store.dump(design) == before


def test_saved_and_read_back_it_is_the_same():
    design = ecad_lamp.lamp()
    back = store.load(store.dump(design))
    assert back == design and max(track.x1 for track in back.board.tracks) < 30 * MM
