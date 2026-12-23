# SPDX-License-Identifier: LGPL-2.1-or-later
"""Net classes, clearances and custom rules. The expected numbers were measured with kicad-cli 10.0.9 on the same cases."""

import types

import pytest

from fission180.ecad import dru
from fission180.ecad import model as m
from fission180.ecad.netrules import NetRules, matches, own_clearance, pair_base, pair_partner


def rules(**more):
    return m.Rules(
        classes=[
            m.NetClass(),
            m.NetClass("HV", clearance=500_000, track=300_000, priority=1, via=-1, via_drill=-1),
            m.NetClass("LV", clearance=100_000, track=-1, priority=0, via=-1, via_drill=-1),
            m.NetClass("WD", clearance=-1, track=1_000_000, priority=2),
        ],
        assignments={"H": ["HV"], "L": ["LV"], "L2": ["LV"], "M": ["HV", "LV"], "W": ["WD"], "W2": ["WD"]},
        patterns=[["P*", "HV"], ["P1", "LV"]],
        **more,
    )


@pytest.mark.parametrize(
    "a, b, want",
    [("D", "D2", 200), ("H", "D", 500), ("L", "L2", 100), ("L", "D", 200), ("M", "L", 100), ("W", "W2", 200), ("W", "L", 200)],
)
def test_the_larger_of_the_two_classes_counts(a, b, want):
    assert NetRules(rules()).clearance(a, b) == want * 1000
    assert NetRules(rules()).clearance(b, a) == want * 1000


@pytest.mark.parametrize(
    "a, b, own_a, own_b, board, want",
    [
        ("D", "D2", 50, None, 30, 50),
        ("D", "H", 50, None, 30, 50),
        ("D", "D2", 50, 300, 30, 300),
        ("D", "D2", 50, None, 150, 150),
        ("D", "D2", 50, 300, 150, 300),
        ("H", "L", 50, None, 150, 150),
    ],
)
def test_a_pads_own_clearance_takes_the_classes_place_but_not_the_boards(a, b, own_a, own_b, board, want):
    own_a, own_b = (None if x is None else x * 1000 for x in (own_a, own_b))
    assert NetRules(rules(clearance=board * 1000)).clearance(a, b, own_a, own_b) == want * 1000


def test_the_pads_clearance_wins_over_the_footprints_and_zero_is_not_given():
    footprint = m.BoardFootprint(clearance=400_000)
    assert own_clearance(m.Pad(clearance=50_000), footprint) == 50_000
    assert own_clearance(m.Pad(), footprint) == 400_000
    assert own_clearance(m.Pad(clearance=0), m.BoardFootprint()) is None


def test_values_come_from_the_first_class_that_gives_them():
    made = NetRules(rules())
    assert made.classes("M") == ["LV", "HV", "Default"]
    assert made.classes("P1") == ["LV", "HV", "Default"] and made.classes("P2") == ["HV", "Default"]
    assert made.classes("") == ["Default"]
    assert made.net_class("M").clearance == 100_000  # LV
    assert made.width("M") == 300_000  # HV: LV gives none
    assert made.via("M") == (600_000, 300_000)  # Default
    assert made.width("W") == 1_000_000 and made.width("D") == 250_000
    assert NetRules(rules(track=400_000)).width("M") == 400_000
    missing = rules()
    missing.assignments["X"] = ["Gone"]
    assert NetRules(missing).missing() == [("X", "Gone")]


def test_patterns_are_wildcards_or_regular_expressions_over_the_whole_name():
    nets = ["P1", "Q1", "Q12", "R1", "S1", "X1", "X[12]", "Y1", "Y{1..3}", "/Z", "/Z1", "/WW", "/sheet/W"]
    patterns = ["p1", "Q?", "(R|S)1", "X[12]", "Y{1..3}", "/Z", "*W"]
    found = [net for net in nets if any(matches(p, net) for p in patterns)]
    assert found == ["Q1", "R1", "S1", "X1", "X[12]", "Y{1..3}", "/Z", "/WW", "/sheet/W"]  # KiCad's own list


def test_pairs_by_name():
    assert pair_partner("USB_D+") == "USB_D-" and pair_base("USB_D-") == "USB_D"
    assert pair_partner("CLK_N") == "CLK_P" and pair_base("CLK_P") == "CLK"
    assert pair_partner("GND1") == "" or pair_partner("GND1") != "GND1"
    assert pair_partner("LED") == "" and pair_base("LED") == ""


# ------------------------------------------------------------------------------------------- custom rules
class Env:
    def __init__(self, made):
        self.rules = made

    def classes(self, net):
        return self.rules.classes(net)

    def in_area(self, node, layer, name, whole):
        return name == "area" and node.net == "H"

    def pair_name(self, net):
        return pair_base(net)

    def groups(self, node):
        return ["Power"]


def node(kind="Track", net="", layers=("F.Cu",), obj=None, owner=None):
    return types.SimpleNamespace(type=kind, net=net, layers=layers, obj=obj or m.Track(net=net), owner=owner)


NETS = ["H", "M", "P1", "P2", "Q", ""]


@pytest.mark.parametrize(
    "condition, want",
    [
        ("A.NetClass=='HV'", ["H", "M", "P1", "P2"]),
        ("A.NetClass=='LV'", ["M", "P1"]),
        ("A.NetClass=='Default'", NETS),
        ("A.NetClass=='LV,HV'", []),
        ("A.NetClass=='LV,HV,Default'", ["M", "P1"]),
        ("A.NetClass != 'HV'", ["Q", ""]),
        ("A.NetClass=='hv'", ["H", "M", "P1", "P2"]),
        ("A.hasNetclass('HV')", ["H", "M", "P1", "P2"]),
        ("A.NetName=='p*'", ["P1", "P2"]),
        ("!(A.NetName=='P1')", ["H", "M", "P2", "Q", ""]),
        ("A.Width > 0.1mm", NETS),
        ("A.Width > 8mil && A.Type=='Track'", []),
        ("A.Type=='Track' && A.Layer=='F.Cu' && A.NetName==''", [""]),
        ("A.insideArea('area') || A.NetName == 'Q'", ["H", "Q"]),
        ("A.memberOf('power') && A.NetName == 'M'", ["M"]),
        ("L == 'F.Cu' && A.NetName == 'M'", ["M"]),
        ("A.Width == 0.1mm + 2 * 0.05mm", NETS),
    ],
)
def test_conditions(condition, want):
    """The lists of the class and name conditions are KiCad's own answers."""
    env, test = Env(NetRules(rules())), dru.compile_condition(condition)
    assert [net for net in NETS if test(node(net=net), None, "F.Cu", env)] == want


def test_the_last_rule_that_fits_counts():
    text = """(version 1)
# a comment (with brackets
(rule two (constraint clearance (min 0.07mm)))
(rule one (layer outer) (severity warning) (condition "A.NetClass == 'HV' && B.NetName == 'A'") (constraint clearance (min 2mil)))
"""
    read = dru.read(text)
    assert read.problems == []
    env = Env(NetRules(rules()))

    def limit(a, b, layer="F.Cu"):
        return next(c.min for rule, c in read.of("clearance") if rule.fits(node(net=a), node(net=b), layer, env))

    assert limit("A", "H") == limit("H", "A") == 50_800  # either way round
    assert limit("B", "H") == 70_000 and limit("A", "H", "In1.Cu") == 70_000
    assert read.of("clearance")[0][0].severity == "warning"


def test_what_is_not_understood_is_said():
    read = dru.read(
        """(version 1)
(rule w (condition "A.Foo=='A'") (constraint track_width (min 0.3mm)))
(rule q (constraint nonsense (min 1mm)) (constraint track_width (min 0.2)(max 5 mm)))
(rule d (constraint disallow track via) (constraint creepage (min 5mm)))
(rule e (condition "A.NetName = 'A'") (constraint disallow pad))
(other)
"""
    )
    assert [one.name for one in read.rules] == ["q", "d"]
    assert read.rules[0].constraints["track_width"].min == 200_000
    assert read.rules[0].constraints["track_width"].max == 5_000_000
    assert read.rules[1].constraints["disallow"].words == ["track", "via"]
    said = "\n".join(read.problems)
    for word in ("Foo", "nonsense", "creepage", '"other"', '"e"'):
        assert word in said
    assert dru.read("(rule x").problems and dru.read("").problems == []
