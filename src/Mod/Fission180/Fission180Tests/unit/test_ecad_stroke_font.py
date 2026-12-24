# SPDX-License-Identifier: LGPL-2.1-or-later
"""The stroke font: a text takes the room it has in a file exported by KiCad, stands where it stands there, and every
character that a board is likely to hold is drawn. The numbers come from kicad-cli 10.0.9's Gerber files."""

import pytest

from fission180.ecad import stroke_font as font
from fission180.ecad.model import TextStyle

# the room of some characters in letter heights, measured on "H?H" minus "HH"
ROOM = {
    " ": 0.762, "!": 0.476, "#": 1.0, "%": 1.143, "&": 1.238, "(": 0.666, "+": 1.238, "-": 1.238, ".": 0.476, "/": 1.047,
    "0": 0.952, "1": 0.952, "8": 0.952, "@": 1.285, "A": 0.857, "B": 1.0, "E": 0.904, "I": 0.476, "J": 0.762, "K": 1.0,
    "L": 0.809, "M": 1.143, "O": 1.047, "T": 0.762, "V": 0.857, "W": 1.143, "Z": 0.952, "_": 0.762, "a": 0.904,
    "c": 0.857, "f": 0.571, "i": 0.476, "l": 0.524, "m": 1.333, "r": 0.619, "s": 0.809, "t": 0.571, "w": 1.047,
    "z": 0.809, "|": 0.952, "°": 0.762, "±": 1.238, "µ": 1.047, "Ω": 1.143, "é": 0.857, "Å": 0.857, "ß": 1.095,
}  # fmt: skip


def box(chains):
    xs = [x for chain in chains for x, _y in chain]
    ys = [y for chain in chains for _x, y in chain]
    return min(xs), min(ys), max(xs), max(ys)


def test_room_is_kicads():
    style = TextStyle(height=1_000_000)
    for char, room in ROOM.items():
        assert font.width_of(char, style) == pytest.approx(room * 1e6, abs=1_100), char


def test_room_of_cyrillic_letters_is_kicads():
    rooms = {18: "ГҐвлчъэясє", 19: "бднпцрао", 20: "ЗУЧи", 21: "БЬЭЯЄ", 22: "ИЙЛПФЦмф", 23: "Ъ", 24: "Джыщш№", 26: "ю",
             29: "Ы", 30: "ШЩЮ", 32: "Ж", 14: "т", 15: "гґ", 16: "зу", 17: "кьхѕ", 12: "ї", 10: "ЇІіј"}  # fmt: skip
    assert {char: font.glyph(char)[0] for room in rooms for char in rooms[room]} == {
        char: room for room in rooms for char in rooms[room]
    }


def test_place_of_a_letter():
    """H 1 mm high with a 0.01 mm pen: where kicad-cli puts its strokes (0.245..0.816 across is KiCad's own H)."""
    for vertical, top, foot in (("", -0.538, 0.462), ("top", 0.047, 1.047), ("bottom", -1.123, -0.123)):
        style = TextStyle(height=1_000_000, thickness=10_000, justify="left", vertical=vertical)
        x0, y0, x1, y1 = box(font.strokes("H", style))
        assert (y0, y1) == (pytest.approx(top * 1e6, abs=1_500), pytest.approx(foot * 1e6, abs=1_500))
        assert 0.2e6 < x0 < 0.26e6 and 0.8e6 < x1 < 0.86e6
    lines = font.strokes("H\nH\nH", TextStyle(height=1_000_000, thickness=10_000))
    assert box(lines)[1::2] == (pytest.approx(-2.148e6, abs=2_000), pytest.approx(2.072e6, abs=2_000))


def test_pen():
    assert font.thickness(TextStyle(height=1_000_000)) == 125_000
    assert font.thickness(TextStyle(height=1_000_000, bold=True)) == 200_000
    assert font.thickness(TextStyle(height=1_000_000, thickness=300_000)) == 250_000
    assert font.thickness(TextStyle(height=1_000_000, width=800_000, thickness=150_000)) == 150_000


def test_turned_and_from_the_back():
    style = TextStyle(height=1_000_000, justify="left")
    x0, y0, x1, y1 = box(font.strokes("ABC", style, 5_000_000, 7_000_000, 90))
    assert y1 < 7_000_000 and y0 > 7_000_000 - font.width_of("ABC", style) - 300_000  # upwards on the screen
    back = box(font.strokes("ABC", style, 0, 0, 0, mirror=True))
    front = box(font.strokes("ABC", style, 0, 0, 0))
    assert (back[0], back[2]) == (pytest.approx(-front[2], abs=1), pytest.approx(-front[0], abs=1))
    assert back[1] == front[1]


def test_markup():
    style = TextStyle(height=1_000_000, thickness=10_000, justify="left")
    assert font.shown("~{RESET}") == "RESET" and font.shown("V_{CC}") == "VCC" and font.shown("A{slash}B") == "A/B"
    assert font.shown("~x {a} 5~") == "~x {a} 5~" and font.shown("~{open") == "~{open"
    plain, barred = font.strokes("HH", style), font.strokes("~{HH}", style)
    assert barred[: len(plain)] == plain and len(barred) == len(plain) + 1
    assert barred[-1][0][1] == pytest.approx(-0.8155e6, abs=2_500)
    assert font.width_of("~{HH}", style) == font.width_of("HH", style)
    low, high = box(font.strokes("_{H}", style)), box(font.strokes("^{H}", style))
    assert low[3] == pytest.approx(0.5726e6, abs=2_000) and high[1] == pytest.approx(-0.6274e6, abs=2_000)
    assert low[3] - low[1] == pytest.approx(0.8e6, abs=2)


def test_every_likely_character_is_drawn():
    signs = [chr(c) for c in list(range(0x21, 0x7F)) + list(range(0xA1, 0x100)) if c != 0xAD]
    signs += list("ΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩαβγδεζηθικλμνξοπρστυφχψωΩμČčŠšŽžŐőŰűĄąĘęŁł–—•…€™←↑→↓≤≥≠∞√⌀")
    signs += [chr(c) for c in range(0x410, 0x450)] + list("ЁёЄєЇїІіҐґЅѕЈј№")
    assert [c for c in signs if not font.has(c)] == []
    for char in signs:
        room, chains = font.glyph(char)
        assert chains and all(len(chain) > 1 for chain in chains), char
        xs = [x for chain in chains for x, _y in chain]
        assert min(xs) > -1 and max(xs) < room + 1, char
        assert all(-8 <= y <= 30 for chain in chains for _x, y in chain), char
    assert not font.has("漢") and font.strokes("漢", TextStyle())


def test_nothing_and_blank():
    assert font.strokes("", TextStyle()) == [] and font.strokes("  \n ", TextStyle()) == []
    assert font.width_of("", TextStyle()) == 0
    assert font.strokes("U1", TextStyle(height=0, thickness=150_000)) == []
