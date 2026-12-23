# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's notation, read and written."""

import pytest

from fission180.ecad.kicad import sexpr as s

TEXT = '(a (b "x \\"y\\" \\\\ (z)\\nnew" 1.50) (hide yes) (pts (xy 1 2) (xy 3 4)) word (c))'


def test_round_trip():
    node = s.parse(TEXT)
    assert node[1][1] == 'x "y" \\ (z)\nnew' and isinstance(node[1][1], s.Quoted) and node[1][2] == "1.50"
    assert s.parse(s.write(node)) == node
    assert s.one_line(node) == TEXT
    assert isinstance(s.parse(s.write(node))[1][1], s.Quoted)


def test_reading_values():
    node = s.parse('(pin (at 1.5 -2 90) (hide) (length 2.54) (name "A" (effects)) locked)')
    assert s.point(s.child(node, "at")) == (1_500_000, -2_000_000)
    assert s.flag(node, "hide") and s.flag(node, "locked") and not s.flag(node, "dnp")
    assert s.nm(s.value(node, "length")) == 2_540_000 and s.value(node, "name") == "A"
    assert s.value(node, "none", "x") == "x" and s.values(node) == ["locked"]
    assert not s.flag(s.parse('(a (hide no))'), "hide") and not s.flag(s.parse('(a "hide")'), "hide")


def test_numbers():
    assert s.atom(0.1 + 0.2) == "0.3" and s.atom(-0.0) == "0" and s.atom(90.0) == "90" and s.atom(7) == "7"


@pytest.mark.parametrize("bad", ["", "(a", "(a))", "word", "(a) (b)"])
def test_broken(bad):
    with pytest.raises(s.SexprError):
        s.parse(bad)
