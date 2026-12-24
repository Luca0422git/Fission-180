# SPDX-License-Identifier: LGPL-2.1-or-later
"""The electronics data model: saved and read back whole, lengths, and where symbols and pads land."""

import pytest

from fission180.ecad import model as m
from fission180.ecad import place, store, units


def sample():
    design = m.new_design("Lamp")
    design.library.parts.append(m.Part(name="LED", pads={"1": ["A", "B"]}))
    resistor = m.Symbol(name="R", library="Device", pins=[m.Pin(number="1", y=3_810_000, angle=270)])
    m.set_field(resistor, "Reference", "R")
    design.schematic.symbols["Device:R"] = resistor
    placed = m.SheetSymbol(symbol="Device:R", x=10, y=20)
    m.set_field(placed, "Reference", "R1")
    design.schematic.top.symbols.append(placed)
    design.board.footprints.append(
        m.BoardFootprint(name="R_0805", pads=[m.Pad(number="1", x=-1000, layers=["F.Cu"])], x=5, side="back")
    )
    design.board.tracks.append(m.Track(1, 2, 3, 4, mid=[5, 6]))
    design.board.zones.append(
        m.Zone(net="GND", outline=[[[(0, 0), (9, 0), (9, 9)]]], filled={"F.Cu": [[[[0, 0], [1, 0], [1, 1]]]]}, keepout={"pads": True})
    )
    design.board.extra.append('(future "thing" 1)')
    return design


def test_saved_and_read_back_whole():
    design = sample()
    texts = store.dump(design)
    assert set(texts) == set(store.NAMES)
    assert "R_0805" not in texts["board"] and "R_0805" in texts["board_footprints"]
    back = store.load(texts)
    assert back == design
    assert store.dump(back) == texts
    assert design.board.footprints[0].reference == ""


def test_one_section_alone():
    design = sample()
    texts = store.dump(design)
    design.board.tracks.append(m.Track(layer="B.Cu"))
    texts.update(store.dump(design, ["board_tracks"]))
    assert store.load(texts) == design
    with pytest.raises(ValueError):
        store.dump(design, ["tracks"])


def test_a_newer_version_is_kept_or_refused():
    data = m.Track().to_dict()
    data["shiny"] = 7
    assert m.Track.from_dict(data).to_dict()["shiny"] == 7
    with pytest.raises(ValueError, match="newer Fission 180"):
        store.load({"design": '{"format": %d}' % (m.FORMAT + 1)})


def test_copy_with_new_uids():
    one = sample().board
    two = one.copy(fresh=True)
    assert two.tracks[0].uid != one.tracks[0].uid and one.copy() == one
    two.tracks[0].uid = one.tracks[0].uid
    assert two.tracks[0] == one.tracks[0]


@pytest.mark.parametrize("text", ["0", "1.5", "-0.0002", "0.000001", "-25.4", "304.8"])
def test_millimetres(text):
    assert units.mm_text(units.nm(text)) == text


def test_layers_and_stack():
    assert [one.name for one in m.default_layers(4)][:4] == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    for copper in (2, 4, 6):
        assert sum(one.thickness for one in m.default_stack(copper)) == 1_600_000
    assert m.Board(layers=m.default_layers(4)).copper == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    with pytest.raises(ValueError):
        m.default_layers(3)


# A pin at (0, +2.54) in the library (above the middle) and one at (+1, 0): where a person sees them on the sheet
@pytest.mark.parametrize(
    "angle, mirror, above, right",
    [
        (0, "", (0, -254), (100, 0)),
        (90, "", (-254, 0), (0, -100)),
        (180, "", (0, 254), (-100, 0)),
        (270, "", (254, 0), (0, 100)),
        (0, "x", (0, 254), (100, 0)),
        (0, "y", (0, -254), (-100, 0)),
        (90, "x", (-254, 0), (0, 100)),
        (90, "y", (254, 0), (0, -100)),
        (270, "x", (254, 0), (0, -100)),
    ],
)
def test_symbol_on_the_sheet(angle, mirror, above, right):
    placed = m.SheetSymbol(x=1000, y=1000, angle=angle, mirror=mirror)
    matrix = place.symbol_matrix(placed)
    assert place.apply(matrix, 0, 254) == (1000 + above[0], 1000 + above[1])
    assert place.apply(matrix, 100, 0) == (1000 + right[0], 1000 + right[1])


def test_a_turned_pad():
    placed = m.BoardFootprint(x=1000, y=1000, angle=90)
    assert place.pad_position(placed, m.Pad(x=100)) == (1000, 900)  # a quarter turn to the left: up
    matrix = place.pad_matrix(placed, m.Pad(x=100, angle=90))
    assert place.apply(matrix, 10, 0) == (990, 900)
    assert place.expand_layers(["*.Cu", "F.Mask"], ["F.Cu", "In1.Cu", "B.Cu"]) == ["F.Cu", "In1.Cu", "B.Cu", "F.Mask"]
