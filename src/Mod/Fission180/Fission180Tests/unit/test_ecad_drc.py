# SPDX-License-Identifier: LGPL-2.1-or-later
"""The rule check: for every rule a small board just inside the limit and one just outside. What is a finding and what is
not was measured with kicad-cli 10.0.9 on the same boards (tools/fission180/ecad/compare_drc.py does it on real ones)."""

import time

import pytest

from fission180.ecad import board_ops, drc, items
from fission180.ecad import model as m
from fission180.ecad import netlist, pour
from fission180.ecad.parts import packages
from fission180.ecad.units import MM, nm

THRU = {"kind": "thru", "shape": "circle", "layers": ["*.Cu", "*.Mask"]}
NPTH = dict(THRU, kind="npth")


def pad(uid, x=0, y=0, w=1, h=None, net="", number="1", drill=0, **more):
    more.setdefault("layers", ["F.Cu", "F.Mask", "F.Paste"])
    return m.Pad(number=number, x=nm(x), y=nm(y), width=nm(w), height=nm(w if h is None else h), net=net, uid=uid, drill=nm(drill), **more)


def part(uid, x, y, *things, **more):
    one = m.BoardFootprint(name=uid, uid=uid, x=nm(x), y=nm(y), **more)
    m.set_field(one, "Reference", uid.upper(), hidden=True)
    for thing in things:
        (one.pads if isinstance(thing, m.Pad) else one.zones if isinstance(thing, m.Zone) else one.graphics).append(thing)
    return one


def track(uid, x1, y1, x2, y2, net="", w=0.2, layer="F.Cu"):
    return m.Track(nm(x1), nm(y1), nm(x2), nm(y2), nm(w), layer, net, uid=uid)


def via(uid, x, y, net="", size=0.6, drill=0.3, **more):
    return m.Via(nm(x), nm(y), nm(size), nm(drill), net=net, uid=uid, **more)


def ring(x1, y1, x2, y2):
    return [(nm(x1), nm(y1)), (nm(x2), nm(y1)), (nm(x2), nm(y2)), (nm(x1), nm(y2))]


def line(uid, x1, y1, x2, y2, layer="F.SilkS", w=0.12, **more):
    return m.Graphic("line", [(nm(x1), nm(y1)), (nm(x2), nm(y2))], nm(w), layer=layer, uid=uid, **more)


def rect(uid, x1, y1, x2, y2, layer="F.CrtYd", w=0.05, **more):
    return m.Graphic("rect", [(nm(x1), nm(y1)), (nm(x2), nm(y2))], nm(w), layer=layer, uid=uid, **more)


def zone(uid, outline, net="GND", fills=None, layer="F.Cu", **more):
    fills = [[ring(*outline)]] if fills is None else fills
    return m.Zone(net=net, layers=[layer], outline=[[ring(*outline)]], filled={layer: fills}, uid=uid, fresh=True, **more)


def text(uid, words, x, y, layer="F.SilkS", h=1.0, t=0.15, **more):
    style = m.TextStyle(height=nm(h), width=nm(h), thickness=nm(t), mirror=layer.startswith("B."))
    for key, value in more.items():
        setattr(style, key, value)
    return m.Graphic("text", [(nm(x), nm(y))], layer=layer, text=words, style=style, uid=uid)


def design(*things, edge=True, rules=None):
    made = m.new_design()
    board = made.board
    made.rules = rules or m.Rules()
    lists = {m.BoardFootprint: board.footprints, m.Track: board.tracks, m.Via: board.vias, m.Zone: board.zones, m.Graphic: board.graphics}
    for one in things:
        lists[type(one)].append(one)
    if edge:
        board.graphics.append(rect("edge", 0, 0, 100, 100, "Edge.Cuts"))
    return made


def names(found):
    return sorted((one.rule, *sorted(one.items)) for one in found)


def check(rule, *things, **more):
    """[(uids)] of the findings of that rule."""
    return [found[1:] for found in names(drc.check(design(*things, **more), only={rule} if isinstance(rule, str) else rule))]


# ---------------------------------------------------------------------------------------------- copper on copper
@pytest.mark.parametrize("gap, bad", [(0.2, False), (0.1996, False), (0.1994, True), (0.19, True)])
def test_clearance_just_inside_and_just_outside(gap, bad):
    things = [part("a", 10, 10, pad("pa", net="A")), part("b", 11 + gap, 10, pad("pb", net="B"))]
    found = drc.check(design(*things), only={"clearance"})
    assert names(found) == ([("clearance", "pa", "pb")] if bad else [])
    if bad:
        assert found[0].value == pytest.approx(nm(gap), abs=1) and found[0].limit == 200_000
        assert found[0].place == (nm(10.5) + nm(gap) // 2, pytest.approx(nm(10), abs=nm(0.6)))
        assert found[0].layer == "F.Cu" and found[0].severity == "error"
        assert "Pad 1 of A (A)" in found[0].text and "0.2 mm is needed" in found[0].text


def test_only_copper_of_other_nets_and_on_the_same_layer_counts():
    assert check("clearance", track("a", 5, 5, 9, 5, "A"), track("b", 5, 5.3, 9, 5.3, "A")) == []
    assert check("clearance", track("a", 5, 5, 9, 5, "A"), track("b", 5, 5.3, 9, 5.3, "B", layer="B.Cu")) == []
    assert check("clearance", track("a", 5, 5, 9, 5, "A"), track("b", 5, 5.3, 9, 5.3, "B")) == [("a", "b")]
    assert check("clearance", via("a", 5, 5, "A"), track("b", 5, 5.45, 9, 5.45, "B", layer="B.Cu")) == [("a", "b")]


def test_shorts_and_crossings_have_their_own_names():
    rules = set(drc.COPPER_RULES)
    assert check(rules, track("a", 5, 5, 10, 5, "A"), track("b", 7, 3, 7, 7, "B")) == [("a", "b")]
    found = drc.check(design(track("a", 5, 5, 10, 5, "A"), track("b", 7, 3, 7, 7, "B")), only=rules)
    assert names(found) == [("tracks_crossing", "a", "b")] and found[0].place == (nm(7), nm(5))
    found = drc.check(design(track("a", 5, 5, 10, 5, "A"), track("b", 5, 5.2, 10, 5.2, "B")), only=rules)
    assert names(found) == [("shorting_items", "a", "b")]
    found = drc.check(design(part("a", 5, 5, pad("p", net="A")), track("b", 5, 5, 10, 5)), only=rules)
    assert names(found) == [("clearance", "b", "p")]  # copper without a net


def test_a_net_tie_may_join_its_nets():
    pads = [pad("1", -1, net="A"), pad("2", 1, net="B", number="2"), line("g", -1, 0, 1, 0, "F.Cu", 0.5)]
    rules = set(drc.COPPER_RULES)
    assert check(rules, part("t", 9, 9, *pads)) != []
    assert check(rules, part("t", 9, 9, *pads, net_ties=["1, 2"])) == []


def test_a_pour_keeps_its_own_clearance():
    pour = zone("z", (5, 5, 20, 10), clearance=nm(0.5))
    assert check("clearance", pour, track("t", 5, 10.55, 20, 10.55, "A")) == [("t", "z")]
    assert check("clearance", pour, track("t", 5, 10.61, 20, 10.61, "A")) == []
    assert check("clearance", pour, track("t", 5, 10.05, 20, 10.05, "GND")) == []


def test_custom_rules_change_the_limit_and_the_severity():
    things = [track("a", 5, 5, 20, 5, "A"), track("b", 5, 5.3, 20, 5.3, "B"), track("c", 5, 8, 20, 8, "A"), track("d", 5, 8.3, 20, 8.3, "C")]
    text_ = '(version 1)(rule near (severity warning) (condition "A.NetName == \'B\'") (constraint clearance (min 0.09mm)))'
    found = drc.check(design(*things, rules=m.Rules(custom=text_)), only={"clearance"})
    assert names(found) == [("clearance", "c", "d")]
    found = drc.check(design(*things, rules=m.Rules(custom=text_.replace("0.09", "0.11"))), only={"clearance"})
    assert [(one.severity, *sorted(one.items)) for one in found] == [("error", "c", "d"), ("warning", "a", "b")]
    found = drc.check(design(rules=m.Rules(custom="(rule x (constraint wobble (min 1mm)))")))
    assert any("wobble" in note for note in found.notes)


def test_areas_of_custom_rules():
    area = m.Zone(name="dense", layers=["F.Cu"], outline=[[ring(0, 0, 10, 10)]], keepout={}, uid="area")
    things = [area, track("a", 5, 5, 9, 5, "A"), track("b", 5, 5.3, 9, 5.3, "B"), track("c", 25, 5, 29, 5, "A"), track("d", 25, 5.3, 29, 5.3, "B")]
    custom = "(rule d (condition \"A.%s('dense')\") (constraint clearance (min 0.08mm)))"
    for word in ("insideArea", "intersectsArea", "enclosedByArea"):
        assert check("clearance", *things, rules=m.Rules(custom=custom % word)) == [("c", "d")]


# ---------------------------------------------------------------------------------------------- sizes and holes
@pytest.mark.parametrize(
    "rule, good, bad",
    [
        ("track_width", track("t", 5, 5, 9, 5, w=0.25), track("t", 5, 5, 9, 5, w=0.2499)),
        ("via_diameter", via("v", 5, 5, size=0.5, drill=0.3), via("v", 5, 5, size=0.499, drill=0.3)),
        ("via_diameter", via("v", 5, 5, size=0.3, drill=0.1, kind="micro"), via("v", 5, 5, size=0.19, drill=0.1, kind="micro")),
        ("drill_out_of_range", via("v", 5, 5, drill=0.3), via("v", 5, 5, drill=0.299)),
        ("microvia_drill_out_of_range", via("v", 5, 5, size=0.3, drill=0.1, kind="micro"), via("v", 5, 5, size=0.3, drill=0.09, kind="micro")),
        ("annular_width", via("v", 5, 5, size=0.6, drill=0.4), via("v", 5, 5, size=0.6, drill=0.41)),
    ],
)
def test_sizes(rule, good, bad):
    rules = m.Rules(track=nm(0.25))
    assert check(rule, good, rules=rules) == [] and check(rule, bad, rules=rules) == [(bad.uid,)]


@pytest.mark.parametrize(
    "one, ring_",
    [
        (pad("p", w=1.6, drill=0.8, **THRU), 0.4),
        (pad("p", w=2, h=1.2, drill=0.8, **dict(THRU, shape="rect")), 0.2),
        (pad("p", w=2, h=1.2, drill=0.8, offset_x=nm(0.5), **dict(THRU, shape="rect")), 0.1),
        (pad("p", w=2, h=1.2, drill=0.8, offset_x=nm(2), **dict(THRU, shape="rect")), -1.4),
        (pad("p", w=2, h=1.4, drill=1.4, drill_height=nm(0.8), **dict(THRU, shape="oval")), 0.3),
        (pad("p", w=2, h=1.4, drill=1.4, drill_height=nm(0.8), **dict(THRU, shape="roundrect")), 0.3),
    ],
)
def test_the_ring_round_a_hole(one, ring_):
    assert drc.annular_ring(one) == pytest.approx(nm(ring_), abs=1000)


def test_a_pads_drill_and_ring():
    assert check("annular_width", part("a", 9, 9, pad("p", w=1, drill=0.8, **THRU))) == []
    assert check("annular_width", part("a", 9, 9, pad("p", w=1, drill=0.85, **THRU))) == [("p",)]
    assert check("annular_width", part("a", 9, 9, pad("p", w=0.8, drill=0.8, **NPTH))) == []
    assert check("drill_out_of_range", part("a", 9, 9, pad("p", w=0.25, drill=0.25, **NPTH))) == [("p",)]
    slot = pad("p", w=1.4, drill=1.0, drill_height=nm(0.25), **THRU)
    assert check("drill_out_of_range", part("a", 9, 9, slot)) == [("p",)]
    assert check("padstack_invalid", part("a", 9, 9, pad("p", **THRU))) == [("p",)]


def test_padstack():
    assert check("padstack", part("a", 9, 9, pad("p", layers=["F.Cu", "B.Cu"]))) == [("p",)]
    assert check("padstack", part("a", 9, 9, pad("p", w=0.8, drill=0.8, **THRU))) == [("p",)]
    assert check("padstack", part("a", 9, 9, pad("p", w=0.9, drill=0.8, **THRU))) == []
    assert check("padstack", part("a", 9, 9, pad("p", purpose="castellated"))) == [("p",)]


def test_holes_near_holes():
    rule = {"hole_to_hole", "holes_co_located"}
    assert check(rule, via("a", 5, 5), via("b", 5.55, 5)) == []
    assert check(rule, via("a", 5, 5), via("b", 5.5, 5)) == [("a", "b")]
    found = drc.check(design(via("a", 5, 5), via("b", 5, 5)), only=rule)
    assert names(found) == [("holes_co_located", "a", "b")]
    both = [pad("1", w=1, drill=1, **NPTH), pad("2", 1.2, w=1, drill=1, **NPTH)]
    assert check(rule, part("x", 9, 9, *both)) == [("1", "2")]


def test_copper_near_holes():
    bare = part("h", 20, 10, pad("n", w=1, drill=1, **NPTH))
    assert check("hole_clearance", bare, track("t", 15, 10.7, 25, 10.7, "A")) == [("n", "t")]
    assert check("hole_clearance", bare, track("t", 15, 10.85, 25, 10.85, "A")) == []
    plated = part("h", 20, 10, pad("n", w=0.9, drill=0.8, net="A", **THRU))
    assert check("hole_clearance", plated, track("t", 15, 10.65, 25, 10.65, "B", w=0.05)) == [("n", "t")]
    assert check("hole_clearance", plated, track("t", 15, 10.65, 25, 10.65, "A", w=0.05)) == []


# --------------------------------------------------------------------------------------------------- the edge
def test_the_boards_edge():
    rule = "copper_edge_clearance"
    assert check(rule, track("t", 0.61, 5, 10, 5)) == [] and check(rule, track("t", 0.59, 5, 10, 5)) == [("edge", "t")]
    assert check(rule, track("t", -5, 5, 10, 5)) == [("edge", "t")]
    assert check(rule, zone("z", (0.4, 5, 9, 9))) == [("edge", "z")] and check(rule, zone("z", (0.5, 5, 9, 9))) == []
    assert check(rule, part("c", 0, 9, pad("p", purpose="castellated", drill=0.5, **THRU))) == []
    assert check(rule, part("c", 0, 9, pad("p", kind="edge"))) == []
    assert check(rule, part("c", 0, 9, pad("p"))) == [("edge", "p")]
    assert check(rule, part("c", 1, 9, pad("p", w=1, drill=1, **NPTH))) == []


def test_the_outline():
    assert check("invalid_outline", edge=False) == [()]
    assert check("invalid_outline") == []
    sides = [line("1", 0, 0, 10, 0, "Edge.Cuts"), line("2", 10, 0, 10, 10, "Edge.Cuts"), line("3", 10, 10, 0, 0, "Edge.Cuts")]
    assert check("invalid_outline", *sides, edge=False) == []
    assert check("invalid_outline", *sides[:2], edge=False) != []
    assert check("invalid_outline", rect("a", 0, 0, 9, 9, "Edge.Cuts"), rect("b", 5, 5, 15, 15, "Edge.Cuts"), edge=False) != []


# ------------------------------------------------------------------------------------------------- courtyards
def test_courtyards():
    def two(x, side="F.CrtYd"):
        return [part("a", 20, 20, rect("ya", -1, -1, 1, 1)), part("b", x, 20, rect("yb", -1, -1, 1, 1, side), side="front" if side[0] == "F" else "back")]

    rule = "courtyards_overlap"
    assert check(rule, *two(21.9)) == [("a", "b")] and check(rule, *two(22)) == [] and check(rule, *two(21, "B.CrtYd")) == []
    inside = [part("a", 20, 20, rect("ya", -3, -3, 3, 3)), part("b", 20, 20, rect("yb", -1, -1, 1, 1))]
    assert check(rule, *inside) == [("a", "b")]
    loose = part("c", 9, 9, line("1", -1, -1, 1, -1, "F.CrtYd"), line("2", 1, -1, 1, 1, "F.CrtYd"))
    assert check("malformed_courtyard", loose) == [("c",)]
    asked = m.Rules(severities={"missing_courtyard": "warning", "pth_inside_courtyard": "warning", "npth_inside_courtyard": "error"})
    assert check("missing_courtyard", loose, part("d", 30, 30, pad("p")), rules=asked) == [("d",)]
    assert check("missing_courtyard", part("d", 30, 30, pad("p"))) == []  # not looked for unless asked
    holes = part("d", 20, 20, pad("p", w=0.6, drill=0.3, **THRU), pad("n", 0.6, 0.6, w=0.5, drill=0.5, **NPTH))
    assert names(drc.check(design(two(50)[0], holes, rules=asked), only={"pth_inside_courtyard", "npth_inside_courtyard"})) == [
        ("npth_inside_courtyard", "a", "n"), ("pth_inside_courtyard", "a", "p")]


# ------------------------------------------------------------------------------------------------- keep-outs
def keepout(x1, y1, x2, y2, *what):
    return m.Zone(name="K", layers=["F.Cu"], outline=[[ring(x1, y1, x2, y2)]], keepout={one: True for one in what}, uid="k")


def test_keep_outs():
    rule = "items_not_allowed"
    assert check(rule, keepout(5, 5, 10, 10, "tracks"), track("a", 2, 7, 6, 7), track("b", 2, 4.9, 20, 4.9),
                 track("c", 6, 8, 8, 8, layer="B.Cu"), via("v", 8, 9)) == [("a",)]
    assert check(rule, keepout(5, 5, 10, 10, "vias"), via("v", 4.8, 8), via("w", 4.6, 7), track("a", 6, 9, 8, 9)) == [("v",)]
    part_ = part("f", 7, 7, pad("p"), pad("n", 1, 1, drill=1, **NPTH), rect("y", -1, -1, 1, 1))
    assert check(rule, keepout(5, 5, 10, 10, "pads"), part_) == [("n",), ("p",)]
    assert check(rule, keepout(5, 5, 10, 10, "footprints"), part_) == [("f",)]
    assert check(rule, keepout(5, 5, 10, 10, "pour"), zone("z", (6, 6, 9, 9))) == [("z",)]
    ban = "(rule no (condition \"A.insideArea('K')\") (constraint disallow via))"
    assert check(rule, keepout(5, 5, 10, 10), via("v", 7, 7), via("w", 17, 7), rules=m.Rules(custom=ban)) == [("v",)]


# ----------------------------------------------------------------------------------------------- connections
def test_unconnected_and_loose_ends():
    a, b = part("a", 10, 10, pad("pa", net="N")), part("b", 20, 10, pad("pb", net="N"))
    assert check("unconnected_items", a, b) == [("pa", "pb")]
    assert check("unconnected_items", a, b, track("t", 10, 10, 20, 10, "N")) == []
    assert check("track_dangling", a, b, track("t", 10, 10, 20, 10, "N")) == []
    assert check("track_dangling", a, track("t", 10, 10, 20, 10, "N")) == [("t",)]
    assert check("via_dangling", a, via("v", 10, 10, "N")) == [("v",)]
    assert check("via_dangling", a, via("v", 10, 10, "N"), track("t", 10, 10, 20, 10, "N", layer="B.Cu")) == []
    # a tee in the middle, and an end inside a wide track
    assert check("track_dangling", a, b, track("t", 10, 10, 20, 10, "N"), track("u", 15, 10, 15, 12, "N"), via("v", 15, 12, "N")) == []


def test_islands_and_thermal_pads():
    def poured(*ways):
        """A pour round a pad with a gap of 0.5 mm, less than all spokes."""
        fills = [[ring(5, 5, 15, 9)], [ring(5, 11, 15, 15)], [ring(5, 9, 9, 11)], [ring(11, 9, 15, 11)]]
        spoke = {"n": ring(9.75, 8, 10.25, 10), "s": ring(9.75, 10, 10.25, 12), "w": ring(8, 9.75, 10, 10.25), "e": ring(10, 9.75, 12, 10.25)}
        from fission180.ecad import poly

        return zone("z", (5, 5, 15, 15), fills=poly.union(fills, [[spoke[one]] for one in ways]), thermal_gap=nm(0.5))

    p = part("a", 10, 10, pad("p", net="GND"))
    assert check("starved_thermal", p, poured("n")) == [("p", "z")]
    assert check("starved_thermal", p, poured("n", "s")) == [] == check("starved_thermal", p, poured("n", "s", "e", "w"))
    assert check("starved_thermal", p, poured("n"), rules=m.Rules(spokes=1)) == []
    # a track into the pour and a via in both hold the pad like a spoke; a track that ends in the gap does not
    assert check("starved_thermal", p, poured("n"), track("t", 10, 10, 13, 10, "GND")) == []
    assert check("starved_thermal", p, poured("n"), track("t", 10, 10, 10.8, 10, "GND", w=0.1)) == [("p", "z")]
    assert check("starved_thermal", p, poured("n"), track("t", 10, 10, 13, 10, "GND", layer="B.Cu")) == [("p", "z")]
    assert check("starved_thermal", p, poured("n"), via("v", 10, 9.6, "GND")) == []
    solid = poured("n")
    solid.connect = "solid"
    assert check("starved_thermal", p, solid) == []
    assert check("isolated_copper", p, poured("n")) == [] and check("isolated_copper", p, poured()) == [("z",)]
    two = zone("z", (5, 5, 30, 15), fills=[[ring(5, 5, 15, 15)], [ring(20, 5, 30, 15)]])
    found = drc.check(design(p, two), only={"isolated_copper"})
    assert names(found) == [("isolated_copper", "z")] and found[0].place[0] >= nm(20)


def test_narrow_places_of_a_pour():
    def two_halves(half):
        body = [(35, 30), (44, 30), (44, 35 - half), (46, 35 - half), (46, 30), (55, 30), (55, 40), (46, 40), (46, 35 + half), (44, 35 + half), (44, 40), (35, 40)]
        return zone("z", (35, 30, 55, 40), fills=[[[(nm(x), nm(y)) for x, y in body]]])

    rules = m.Rules(connection=nm(0.25))
    found = drc.check(design(two_halves(0.1), rules=rules), only={"connection_width"})
    assert names(found) == [("connection_width", "z")]
    assert found[0].value == pytest.approx(nm(0.2), rel=0.02) and nm(44) <= found[0].place[0] <= nm(46)
    assert check("connection_width", two_halves(0.13), rules=rules) == [] == check("connection_width", two_halves(0.1))


def test_narrow_places_between_two_holes_of_a_plane():
    """The plane goes on round them, but what flows between them has 0.1 mm of copper; a dead end is no such place."""
    def plane(*holes):
        return zone("z", (30, 30, 60, 50), fills=[[ring(30, 30, 60, 50), *holes]])

    rules = m.Rules(connection=nm(0.25))
    found = drc.check(design(plane(ring(40, 35, 44, 45), ring(44.1, 35, 48, 45)), rules=rules), only={"connection_width"})
    assert names(found) == [("connection_width", "z")] and found[0].value == pytest.approx(nm(0.1), rel=0.02)
    assert check("connection_width", plane(ring(40, 35, 44, 45), ring(44.3, 35, 48, 45)), rules=rules) == []
    # two sharp corners that point at each other: a disc has room right up to them on both sides
    spikes = [[(nm(x), nm(y)) for x, y in chain] for chain in (((40, 35), (44, 35), (44.98, 40), (44, 45), (40, 45)), ((50, 35), (50, 45), (46, 45), (45.02, 40), (46, 35)))]
    found = drc.check(design(plane(*spikes), rules=rules), only={"connection_width"})
    assert len(found) == 1 and found[0].value == pytest.approx(nm(0.04), rel=0.02) and found[0].place == pytest.approx((nm(45), nm(40)), abs=2000)
    whisker = [(nm(x), nm(y)) for x, y in ((30, 30), (60, 30), (60, 50), (45.1, 50), (45.1, 52), (45, 52), (45, 50), (30, 50))]
    assert check("connection_width", zone("z", (30, 30, 60, 52), fills=[[whisker]]), rules=rules) == []


def test_a_pad_whose_paste_opening_is_smaller_than_nothing():
    one = pad("p", w=1, h=2)
    one.layers = ["F.Cu", "F.Mask", "F.Paste"]
    for margin, count in ((-0.49, 0), (-0.5, 1), (-1, 1)):
        one.margins = {"paste": nm(margin)}
        assert len(drc.check(design(part("a", 10, 10, one)), only={"padstack"})) == count
    one.layers = ["F.Cu", "F.Mask"]
    assert drc.check(design(part("a", 10, 10, one)), only={"padstack"}) == []


def test_a_free_pin_made_of_several_pads_is_no_short():
    def pins(second):
        return part("u", 10, 10, pad("1", net="unconnected-(U1-NC-Pad5)", w=1, h=1), pad("2", x=0.5, net=second, w=1, h=1))

    rules = {"shorting_items", "clearance", "solder_mask_bridge"}
    for number, nets, count in ((("5", "5"), "unconnected-(U1-NC-Pad5)_1", 0), (("5", "6"), "unconnected-(U1-NC-Pad6)", 2), (("5", "5"), "GND", 2)):
        one = pins(nets)
        for each, name in zip(one.pads, number):
            each.number = name
        assert len(drc.check(design(one), only=rules)) == count, (number, nets)


def test_pairs_do_not_see_each_other_through_a_third_track():
    made = design(track("p1", 10, 10, 30, 10, "X_P"), track("n1", 10, 12, 30, 12, "X_N"))
    made.rules.custom = custom("(constraint diff_pair_gap (max 1mm))", "A.inDiffPair('*')")
    assert len(drc.check(made, only={"diff_pair_gap_out_of_range"})) == 1
    made.board.tracks.append(track("n2", 5, 11, 35, 11, "OTHER"))
    assert drc.check(made, only={"diff_pair_gap_out_of_range"}) == []


def test_a_text_that_would_stand_on_its_head_keeps_its_alignment():
    """KiCad 10 turns such a text of a part by 180 degrees about its place and leaves the rest: checked in the Gerber
    files it makes for 57 mixes of side, turn and alignment (jetson-agx-thor-baseboard)."""
    for mirror, right in ((False, True), (True, False)):
        style = m.TextStyle(justify="left", vertical="bottom", mirror=mirror)
        for angle in (0, 180):  # both run the same way
            drawn = items._text_shapes(m.Graphic(kind="text", text="HELLO", points=[(0, 0)], angle=angle, style=style), (1, 0, 0, 1, 0, 0), "HELLO")
            boxes = [one.bounds for one in drawn]
            assert (min(b[0] for b in boxes) > -nm(0.3)) is right and (max(b[2] for b in boxes) < nm(0.3)) is not right
            assert max(b[3] for b in boxes) < nm(0.3)


def test_pours_of_one_rank():
    a, b = zone("a", (5, 5, 15, 15), fills=[]), zone("b", (10, 5, 20, 15), fills=[])
    assert check("zones_intersect", a, b) == [("a", "b")]
    b.priority = 1
    assert check("zones_intersect", a, b) == []


# ------------------------------------------------------------------------------------- silk, mask and texts
def test_the_silkscreen():
    own = part("a", 20, 30, pad("p"), line("l", -2, 0, 2, 0))
    assert check("silk_over_copper", own) == [("l", "p")]
    own.pads[0].layers = ["F.Cu"]  # no opening in the mask: it is printed on it
    assert check("silk_over_copper", own) == []
    two = [part("a", 40, 30, line("1", -2, 0, 2, 0)), part("b", 40, 30.05, line("2", -2, 0, 2, 0))]
    assert check("silk_overlap", *two) == [("1", "2")]
    assert check("silk_overlap", line("1", 60, 30, 65, 30), line("2", 62, 28, 62, 32)) == []  # one drawing
    assert check("silk_overlap", line("1", 60, 30, 65, 30), text("t", "HELLO", 62, 30)) == [("1", "t")]
    assert check("silk_edge_clearance", line("1", -1, 60, 3, 60)) == [("1", "edge")]
    assert check("silk_edge_clearance", line("1", 0.07, 60, 3, 60)) == []


def test_the_solder_mask():
    near = [part("a", 10, 10, pad("pa", net="A")), part("b", 11.1, 10, pad("pb", net="B"))]
    made = design(*near)
    assert names(drc.check(made, only={"solder_mask_bridge"})) == []
    made.board.mask_margin = nm(0.06)
    assert names(drc.check(made, only={"solder_mask_bridge"})) == [("solder_mask_bridge", "pa", "pb")]
    made.board.mask_margin, made.board.mask_min_width = nm(0.03), nm(0.05)
    assert names(drc.check(made, only={"solder_mask_bridge"})) == [("solder_mask_bridge", "pa", "pb")]


def test_texts():
    assert check("text_height", text("t", "a", 9, 9, h=0.79)) == [("t",)] and check("text_height", text("t", "a", 9, 9, h=0.8)) == []
    assert check("text_thickness", text("t", "a", 9, 9, t=0.07)) == [("t",)] and check("text_thickness", text("t", "a", 9, 9, t=0.08)) == []
    assert check("text_height", text("t", "a", 9, 9, h=0.5, layer="F.Fab")) == []
    assert check("mirrored_text_on_front_layer", text("t", "a", 9, 9, mirror=True)) == [("t",)]
    assert check("nonmirrored_text_on_back_layer", text("t", "a", 9, 9, layer="B.SilkS", mirror=False)) == [("t",)]
    assert check("text_on_edge_cuts", text("t", "a", 9, 9, layer="Edge.Cuts")) == [("t",)]
    assert check("unresolved_variable", text("t", "${NOPE}", 9, 9)) == [("t",)]


# ------------------------------------------------------------------------------------------------ the whole
def test_accepted_findings_and_severities():
    things = [track("a", 5, 5, 10, 5, "A"), track("b", 5, 5.3, 10, 5.3, "B")]
    made = design(*things)
    first = drc.check(made, only={"clearance"})
    made.rules.exclusions = [first[0].key()]
    again = drc.check(made, only={"clearance"})
    assert again == [] and names(again.accepted) == [("clearance", "a", "b")]
    made.rules = m.Rules(severities={"clearance": "warning"})
    assert drc.check(made, only={"clearance"})[0].severity == "warning"
    made.rules = m.Rules(severities={"clearance": "ignore"})
    assert drc.check(made, only={"clearance"}) == []
    # an exclusion as KiCad writes it into its project file
    made = design(*things)
    for number, one in enumerate(made.board.tracks):
        one.uid = "0000000%d-1111-4222-8333-444444444444" % number
    made.rules.exclusions = [["clearance|7500000|5150000|" + "|".join(one.uid for one in reversed(made.board.tracks)), "a comment"]]
    assert len(drc.check(made, only={"clearance"}).accepted) == 1


def test_an_accepted_finding_that_gets_worse_is_found_again():
    things = [track("a", 5, 5, 10, 5, "A"), track("b", 5, 5.3, 10, 5.3, "B")]
    made = design(*things)
    look = lambda: drc.check(made, only={"clearance"})  # noqa: E731

    def gap(change):  # (mm nearer)
        made.board.tracks[1].y1 = made.board.tracks[1].y2 = nm(5.3 - change)

    first = look()
    drc.accept(made.rules, first[0])
    assert made.rules.exclusions == [first[0].key()] and made.rules.measured == {first[0].key(): first[0].value}
    gap(0.001)
    assert look() == [] and len(look().accepted) == 1  # (as good as the same)
    gap(-0.02)
    assert look() == []  # (better)
    gap(0.04)
    now = look()
    assert len(now) == 1 and now.accepted == [] and now[0].text.endswith(
        "Accepted at %g mm, now %g mm." % (first[0].value / 1e6, first[0].value / 1e6 - 0.04))
    drc.accept(made.rules, now[0])
    assert look() == [] and len(made.rules.exclusions) == 1
    drc.accept(made.rules, now[0], False)
    assert len(look()) == 1 and not made.rules.exclusions and not made.rules.measured


def test_what_was_accepted_without_a_measure_gets_one_at_the_next_check():
    made = design(track("a", 5, 5, 10, 5, "A"), track("b", 5, 5.3, 10, 5.3, "B"))
    key = drc.check(made, only={"clearance"})[0].key()
    made.rules.exclusions = [key]
    made.board.tracks[1].y1 = made.board.tracks[1].y2 = nm(5.29)
    drc.remember(made.rules, drc.check(made, only={"clearance"}))
    value = made.rules.measured[key]
    made.board.tracks[1].y1 = made.board.tracks[1].y2 = nm(5.27)
    found = drc.check(made, only={"clearance"})
    assert len(found) == 1 and found[0].value == value - 20_000
    drc.remember(made.rules, found)
    assert made.rules.measured == {key: value}


def test_area_progress_and_stop():
    things = [track("a", 5, 5, 10, 5, "A"), track("b", 5, 5.3, 10, 5.3, "B"), track("c", 50, 5, 60, 5, "A"), track("d", 50, 5.3, 60, 5.3, "B")]
    assert names(drc.check(design(*things), only={"clearance"}, area=(0, 0, nm(20), nm(20)))) == [("clearance", "a", "b")]
    seen = []
    drc.check(design(*things), progress=lambda done, what: seen.append(done))
    assert seen == sorted(seen) and seen[-1] == 1.0
    stopped = drc.check(design(*things), cancel=lambda: len(seen) > 0)
    assert stopped.stopped and stopped.notes


def test_every_rule_has_a_severity_and_none_is_both_checked_and_not():
    found = {rule for _name, rules, _load in drc._PARTS for rule in rules}
    assert found <= set(drc.SEVERITIES) and not found & set(drc.NOT_CHECKED)


def big_board(parts=300):
    """Parts of eight pads on a grid, tracks from each to the next, a pour on the back."""
    made = design(edge=False)
    made.board.graphics.append(rect("edge", -10, -10, 110, 90, "Edge.Cuts"))
    for n in range(parts):
        x, y = 5 * (n % 20), 5 * (n // 20)
        pads = [pad("p%d_%d" % (n, k), 0.65 * (k % 4) - 1, 2.6 * (k // 4) - 1.3, 0.4, 1, "S%d_%d" % (n // 2, k), str(k + 1)) for k in range(8)]
        made.board.footprints.append(part("u%d" % n, x, y, *pads, rect("y%d" % n, -1.6, -2, 1.6, 2), line("s%d" % n, -1.5, 0, 1.5, 0)))
        for k in range(4):
            x0, y0 = x + 0.65 * k - 1, y - 1.3
            made.board.tracks.append(track("t%d_%d" % (n, k), x0, y0, x0, y0 - 1, "S%d_%d" % (n // 2, k)))
            made.board.tracks.append(track("b%d_%d" % (n, k), x0, y0 - 1, x0 + 0.1, y0 - 1.2, "S%d_%d" % (n // 2, k)))
        made.board.vias.append(via("v%d" % n, x + 1.9, y, "GND"))
    made.board.zones.append(zone("z", (-5, -5, 105, 85), layer="B.Cu"))
    return made


def test_a_board_of_300_parts_is_quick():
    made = big_board()
    start = time.perf_counter()
    found = drc.check(made)
    taken = time.perf_counter() - start
    assert taken < 10
    assert not [one for one in found if one.rule in ("clearance", "shorting_items", "courtyards_overlap")]


def test_live_sees_what_the_whole_check_sees_of_the_moved_part():
    made = big_board(45)
    live = drc.Live(made)
    moved = made.board.footprints[25]
    for step in (0.3, 0.9, 1.4, 2.2, -3.0, 0.05):
        moved.x += nm(step)
        found = live.moved([moved.uid])
        mine = {moved.uid} | {one.uid for one in moved.pads}
        whole = [one for one in drc.check(made, only=set(drc.LIVE_RULES)) if mine & set(one.items) and "z" not in one.items]
        assert names(found) == names(whole)
        assert {one.key(): one.value for one in found} == pytest.approx({one.key(): one.value for one in whole})
    assert names(drc.live(made, [moved])) == names(found)


def test_live_leaves_out_the_pours():
    """They are poured again when the part is put down: what is filled now says nothing about its new place."""
    made = m.new_design("Pour")
    board_ops.set_outline(made, board_ops.rectangle(0, 0, 40 * MM, 30 * MM))
    board_ops.place_footprint(made, packages.make("PinHeader_1x02_2.54mm"), 10 * MM, 10 * MM, reference="J1", nets={"1": "+5V", "2": "GND"})
    board_ops.pour_from_outline(made, ["F.Cu", "B.Cu"], "GND")
    pour.fill(made)
    part = made.board.footprints[0]
    live = drc.Live(made)
    assert not live.moved([part.uid])
    board_ops.move(made, [part.uid], 3 * MM, 0)
    assert not live.moved([part.uid])
    assert "hole_clearance" in {one.rule for one in drc.check(made)}  # (the whole check does say it, until it is filled anew)
    pour.fill(made)
    assert "hole_clearance" not in {one.rule for one in drc.check(made)}


def test_live_is_quick_on_a_board_of_300_parts():
    made = big_board()
    live = drc.Live(made)
    moved = made.board.footprints[150]
    best = 9.0
    for step in (0.3, 0.9, 1.4, 2.2, -3.0, 0.05):
        moved.x += nm(step)
        start = time.perf_counter()
        live.moved([moved.uid])
        best = min(best, time.perf_counter() - start)
    assert best < 0.05  # (some milliseconds; room for a busy machine)


# ------------------------------------------------------------------------------------- against the schematic
def test_board_and_schematic():
    r1 = part("r1", 10, 10, pad("a", -1, net="VCC"), pad("b", 1, net="X", number="2"), path="/s1", library="R")
    r2 = part("r2", 20, 10, pad("c", net="GND"), path="/s2", library="R")
    twin = part("twin", 30, 10, pad("d", net="GND"))
    m.set_field(twin, "Reference", "R2")
    logo = part("logo", 50, 10, board_only=True)
    lost = part("lost", 60, 10)
    r1.name = r2.name = "R_0603"
    made = design(r1, r2, twin, logo, lost)
    rules = set(drc.PARITY_RULES)
    assert not drc.check(made, only=rules)  # a board without a schematic is nothing to complain about
    made.schematic.top.symbols.append(m.SheetSymbol(uid="s1"))
    said = lambda name, path, **more: netlist.PartInfo(name, footprint="R:R_0603", path=path, paths=[path], **more)
    nets = netlist.Netlist(
        parts={"R1": said("R1", "/s1", value="10k", fields={"MPN": "RC0603"}), "R2": said("R2", "/s2", fitted=False), "R3": said("R3", "/box/s3", value="1k")},
        pads={("R1", "1"): "VCC", ("R1", "2"): "GND", ("R2", "1"): "GND", ("R2", "2"): "GND"})
    found = drc.check(made, only=rules, nets=nets)
    assert names(found) == [
        ("duplicate_footprints", "r2", "twin"), ("extra_footprint", "lost"), ("footprint_symbol_field_mismatch", "r1"),
        ("footprint_symbol_mismatch", "r1"), ("footprint_symbol_mismatch", "r2"), ("missing_footprint", "s3"), ("net_conflict", "b"), ("net_conflict", "r2")]
    assert "Pad 2 of R1 is on X; the schematic says GND." in [one.text for one in found]


def test_a_filled_shape_without_a_line_and_a_hole_without_copper():
    on_edge = m.Graphic("poly", [(nm(98), nm(10)), (nm(99.98), nm(10)), (nm(99.98), nm(11))], 0, layer="F.SilkS", fill="solid", uid="fine")
    hole = pad("h", w=4, drill=4, number="", mask_margin=nm(0.1), **NPTH)
    made = design(on_edge, part("p", 50, 50, hole), zone("z", (52.001, 40, 60, 60)))
    assert names(drc.check(made, only={"silk_edge_clearance", "solder_mask_bridge"})) == []
    hole.width = hole.height = nm(4.1)  # now there is a ring of copper that solder may join to the pour
    assert names(drc.check(made, only={"solder_mask_bridge"})) == [("solder_mask_bridge", "h", "z")]


# ------------------------------------------------------------------- lengths and pairs (numbers of kicad-cli 10.0.9)
def custom(text, condition="A.NetClass == 'HS'"):
    return '(version 1)\n(rule r (condition "%s") %s)' % (condition, text)


@pytest.mark.parametrize("text, found", [
    ("(constraint length (min 21mm) (max 24mm))", [("length_out_of_range", "p10", "q10", 20.0), ("length_out_of_range", "p20", "q20", 20.3961),
                                                     ("length_out_of_range", "p30", "q30", 25.16)]),
    ("(constraint length (min 20mm) (max 25.16mm))", []),
    ("(constraint skew (max 0.1mm))", [("skew_out_of_range", "d1", 5.16), ("skew_out_of_range", "d2a", 4.7639)]),
    ("(constraint via_count (max 1))", [("too_many_vias", "d3a", 2e-6)]),
    ("(constraint via_count (max 2))", []),
    ("(constraint track_segment_length (max 12mm))", [("track_segment_length", "d1", 20.0)]),
])
def test_lengths(text, found):
    parts = [part("%s%d" % (k, y), x, y, pad("%s%d" % (k, y), net="D%d" % (y // 10))) for y in (10, 20, 30) for k, x in (("p", 10), ("q", 30))]
    made = design(*parts, track("d1", 10, 10, 30, 10, "D1"), track("d2a", 10, 20, 20, 22, "D2"), track("d2b", 20, 22, 30, 20, "D2"),
                  track("d3a", 10, 30, 20, 30, "D3"), via("v3", 20, 30, "D3"), track("d3b", 20, 30, 25, 30, "D3", layer="B.Cu"),
                  via("v4", 25, 30, "D3"), track("d3c", 25, 30, 30, 30, "D3"), track("stub", 20, 30, 20, 32, "D3", layer="B.Cu"))
    made.rules.classes.append(m.NetClass(name="HS"))
    made.rules.patterns = [["D*", "HS"]]
    made.rules.custom = custom(text)
    rules = {"length_out_of_range", "skew_out_of_range", "too_many_vias", "track_segment_length"}
    said = sorted((one.rule, *one.items, round(one.value / 1e6, 4) if one.value > 9 else one.value / 1e6) for one in drc.check(made, only=rules))
    assert said == found


@pytest.mark.parametrize("text, found", [
    ("(constraint diff_pair_gap (min 0.25mm))", [("diff_pair_gap_out_of_range", 0.2)]),
    ("(constraint diff_pair_gap (min 0.1mm) (max 0.15mm))", [("diff_pair_gap_out_of_range", 0.2)]),
    ("(constraint diff_pair_gap (min 0.1mm) (max 0.3mm))", []),
    ("(constraint diff_pair_uncoupled (max 3mm))", [("diff_pair_uncoupled_length_too_long", 10.018)]),
])
def test_pairs(text, found):
    made = design(track("p1", 10, 10, 30, 10, "X_P"), track("n1", 10, 10.4, 30, 10.4, "X_N"),
                  track("p2", 30, 10, 40, 10, "X_P"), track("n2", 30, 10.4, 40, 11, "X_N"))
    made.rules.custom = custom(text, "A.inDiffPair('*')")
    assert [(one.rule, round(one.value / 1e6, 4)) for one in drc.check(made, only={one[0] for one in found} or {"diff_pair_gap_out_of_range"})] == found


def test_physical_clearances():
    made = design(track("t1", 10, 10, 20, 10, "A"), track("t2", 10, 11, 20, 11, "B"), track("t3", 10, 12.2, 20, 12.2, "A"),
                  track("back", 10, 12.5, 20, 12.5, "C", layer="B.Cu"), via("va", 30, 10, "A"), track("t5", 30.8, 10, 35, 10, "B"))
    made.rules.custom = custom("(constraint physical_clearance (min 1.5mm))", "A.NetName == 'A'")
    assert names(drc.check(made, only={"clearance"})) == [("clearance", "t1", "t2"), ("clearance", "t2", "t3"), ("clearance", "t5", "va")]
    made.rules.custom = custom("(constraint physical_hole_clearance (min 0.7mm))", "A.NetName == 'A'")
    assert names(drc.check(made, only={"hole_clearance"})) == [("hole_clearance", "t5", "va")]


def test_the_two_nets_of_a_pair_may_be_as_close_as_the_pairs_gap():
    made = design(track("p", 10, 10, 20, 10, "X_P"), track("n", 10, 10.32, 20, 10.32, "X_N"),
                  track("a", 10, 20, 20, 20, "QA1"), track("b", 10, 20.32, 20, 20.32, "QA2"))
    made.rules.classes[0].clearance, made.rules.classes[0].pair_gap = nm(0.2), nm(0.1)
    rules = {"clearance", "diff_pair_gap_out_of_range"}
    made.rules.clearance = 0
    assert names(drc.check(made, only=rules)) == [("clearance", "a", "b")]
    made.rules.clearance = nm(0.13)  # the board's least is a pair's least too
    assert names(drc.check(made, only=rules)) == [("clearance", "a", "b"), ("clearance", "n", "p"), ("diff_pair_gap_out_of_range", "n", "p")]
    made.rules.clearance, made.rules.classes[0].pair_gap = 0, nm(0.3)  # a wider gap does not ask for more
    made.rules.classes[0].clearance = nm(0.12)
    assert not drc.check(made, only=rules)


def test_a_track_that_runs_back_over_its_neighbour_is_loose():
    made = design(track("long", 10, 10, 20, 10, "N", 0.3), track("back", 20, 10, 19.95, 10, "N", 0.3),
                  track("short", 40, 10, 40.0003, 10, "M", 0.3), track("one", 30, 10, 40, 10, "M", 0.3), track("two", 40.0003, 10, 50, 10, "M", 0.3))
    assert {one.items[0] for one in drc.check(made, only={"track_dangling"})} == {"long", "back", "one", "two"}


def test_a_net_ties_copper_and_the_tracks_that_come_to_it():
    tie = part("tie", 10, 10, pad("one", -1, w=0.5, net="A"), pad("two", 1, w=0.5, net="B", number="2"),
               line("bridge", -1, 0, 1, 0, "F.Cu", 0.5), net_ties=["1, 2"])
    made = design(tie, track("a", 9.5, 10, 0.5, 10, "A"), track("c", 10, 10.4, 10, 20, "C"))
    assert names(drc.check(made, only=set(drc.COPPER_RULES))) == [("clearance", "bridge", "c")]


def test_a_text_cut_out_of_a_box_covers_the_box():
    word = text("word", "O", 50, 50, h=2)
    made = design(word, line("line", 49.95, 50, 50.05, 50, w=0.1))  # in the middle of the O
    assert not drc.check(made, only={"silk_overlap"})
    word.knockout = True
    assert names(drc.check(made, only={"silk_overlap"})) == [("silk_overlap", "line", "word")]


def test_courtyards_that_share_a_hair_and_pads_in_pieces():
    def pair(shared):
        return design(part("a", 10, 10, rect("ya", -1, -1, 1, 1)), part("b", 12 - shared, 10, rect("yb", -1, -1, 1, 1)))

    assert not drc.check(pair(0.0098), only={"courtyards_overlap"})
    assert names(drc.check(pair(0.0102), only={"courtyards_overlap"})) == [("courtyards_overlap", "a", "b")]
    square = m.Graphic("poly", ring(0.1, -0.3, 0.7, 0.3), 0, fill="solid")
    made = design(part("u", 10, 10, pad("odd", w=0.1, shape="custom", primitives=[square])))
    assert names(drc.check(made, only={"padstack_invalid"})) == [("padstack_invalid", "odd")]
    made.board.footprints[0].pads[0].width = made.board.footprints[0].pads[0].height = nm(0.3)
    assert not drc.check(made, only={"padstack_invalid"})


def test_custom_rules_by_component_class_that_let_things_pass():
    made = design(part("a", 10, 10, pad("p1")), part("b", 30, 10, pad("p2")))
    made.board.footprints[0].extra = ['(component_classes (class "HOLDER"))']
    made.rules.custom = """(version 1)
        (rule none (constraint disallow pad) (condition "A.hasComponentClass('hold*')"))"""
    assert names(drc.check(made, only={"items_not_allowed"})) == [("items_not_allowed", "p1")]
    made.rules.custom = made.rules.custom.replace("(constraint", "(severity exclusion) (constraint")
    found = drc.check(made, only={"items_not_allowed"})
    assert not found and names(found.accepted) == [("items_not_allowed", "p1")]


def test_the_edge_on_the_layer_margin_counts_from_its_side():
    there = design(track("t", 50, 50, 60, 50, "N", w=0.2), line("m", 50, 50.64, 60, 50.64, layer="Margin", w=0.1))
    assert names(drc.check(there, only={"copper_edge_clearance"})) == [("copper_edge_clearance", "m", "t")]
    next(one for one in there.board.graphics if one.uid == "m").width = nm(0.06)
    assert not drc.check(there, only={"copper_edge_clearance"})


def test_a_bare_holes_own_clearance():
    hole = pad("h", w=1, h=1, kind="npth", shape="circle", drill=1)
    made = design(part("a", 10, 10, hole), track("t", 5, 10.9, 15, 10.9, "N", w=0.2))  # 0.3 mm from the hole
    assert not drc.check(made, only={"hole_clearance"})
    made.board.footprints[0].clearance = nm(0.31)
    assert names(drc.check(made, only={"hole_clearance"})) == [("hole_clearance", "h", "t")]
    made.board.footprints[0].clearance, made.rules.custom = 0, "(version 1) (rule r (constraint hole_clearance (min 0.4mm)))"
    assert names(drc.check(made, only={"hole_clearance"})) == [("hole_clearance", "h", "t")]
    made.board.footprints[0].clearance = nm(0.1)
    assert not drc.check(made, only={"hole_clearance"})


def test_an_opening_without_copper_has_to_bare_two_nets():
    opening = pad("o", 0, 0, 2, 2, number="", layers=["F.Mask"])
    made = design(part("p", 50, 50, opening), track("a", 45, 49.5, 55, 49.5, "A", w=0.2))
    assert names(drc.check(made, only={"solder_mask_bridge"})) == []  # one net: nothing to join
    made.board.tracks.append(track("b", 45, 50.5, 55, 50.5, "B", w=0.2))
    assert names(drc.check(made, only={"solder_mask_bridge"})) == [("solder_mask_bridge", "a", "b", "o")]
    made.board.tracks[-1].net = "A"
    assert names(drc.check(made, only={"solder_mask_bridge"})) == []


def test_a_dimension_on_the_layer_of_the_edge():
    made = design(m.Graphic("other", [], 0, layer="Edge.Cuts", text="dimension", uid="d", extra=["(dimension (pts (xy 1.5 -2) (xy 3 4)))"]))
    found = drc.check(made, only={"text_on_edge_cuts"})
    assert names(found) == [("text_on_edge_cuts", "d")] and found[0].place == (1_500_000, -2_000_000)


def test_two_outlines_of_a_courtyard_that_cross_are_one_area():
    room = lambda uid: m.Graphic("rect", [(nm(-1), nm(-1)), (nm(1), nm(1))], nm(0.05), layer="F.CrtYd", uid=uid)
    one, other = part("a", 10, 10, room("ra")), part("b", 13, 10, room("rb"))
    one.graphics.append(m.Graphic("circle", [(nm(1), nm(1)), (nm(1.3), nm(1))], nm(0.05), layer="F.CrtYd", uid="mark"))
    made = design(one, other)
    assert not drc.check(made, only={"malformed_courtyard", "courtyards_overlap"})
    other.x = nm(12.2)  # the mark reaches 0.1 mm into the neighbour, the rest does not
    other.y = nm(10.5)
    assert names(drc.check(made, only={"malformed_courtyard", "courtyards_overlap"})) == [("courtyards_overlap", "a", "b")]


def test_a_rule_by_courtyard_while_the_part_moves():
    room = m.Graphic("rect", [(nm(-1), nm(-1)), (nm(1), nm(1))], nm(0.05), layer="F.CrtYd", uid="ra")
    made = design(part("a", 10, 10, room, pad("p", net="A")), track("t", 10.6, 5, 10.6, 15, "B", w=0.1))
    made.rules.custom = "(version 1) (rule near (constraint clearance (min 0.5mm)) (condition \"A.insideCourtyard('A') && B.insideCourtyard('A')\"))"
    look = drc.Live(made)
    seen = lambda: [one.rule for one in look.moved({"a"}) if one.rule == "clearance"]
    before = seen()
    made.board.footprints[0].x = nm(30)
    away = seen()
    made.board.footprints[0].x = nm(10)
    assert (before, away, seen()) == (["clearance"], [], ["clearance"])


def test_two_holes_made_by_a_laser_may_be_near_each_other():
    vias = [via(uid, x, 10, "N", 0.3, 0.1, kind="micro", layers=["F.Cu", "B.Cu"]) for x, uid in ((10, "a"), (10.2, "b"))]
    made = design(*vias)
    assert not drc.check(made, only={"hole_to_hole"})
    vias[0].kind = "blind"
    assert names(drc.check(made, only={"hole_to_hole"})) == [("hole_to_hole", "a", "b")]


def test_the_mask_between_two_pads_without_a_net():
    made = design(part("p", 50, 50, pad("a", 0, number="1", net=""), pad("b", 1.05, number="2", net="")))
    made.board.mask_margin = nm(0.05)
    assert names(drc.check(made, only={"solder_mask_bridge"})) == [("solder_mask_bridge", "a", "b")]
    made.board.footprints[0].pads[1].number = "1"  # one pad in two pieces
    assert names(drc.check(made, only={"solder_mask_bridge"})) == []


def test_a_pad_that_is_printed_too():
    printed = pad("a", layers=["*.Cu", "*.Mask", "F.SilkS"])
    made = design(part("p", 50, 50, printed, line("l", -2, 0, 2, 0)), text("t", "HELLO", 50, 50))
    found = names(drc.check(made, only={"silk_overlap", "silk_over_copper"}))
    assert ("silk_overlap", "a", "l") in found and ("silk_overlap", "a", "t") in found and ("silk_over_copper", "a") not in found
