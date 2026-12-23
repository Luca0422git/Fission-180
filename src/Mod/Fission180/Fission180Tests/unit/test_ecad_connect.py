# SPDX-License-Identifier: LGPL-2.1-or-later
"""What copper is joined to what. Which cases are joined and which are open is what kicad-cli 10.0.9 says of the same boards."""

import random
import time

import pytest

from fission180.ecad import model as m
from fission180.ecad.connect import Connections, shortest_tree
from fission180.ecad.units import nm


def pad(uid, x, y, net="N", w=1, h=1, thru=False):
    one = m.Pad(number="1", width=nm(w), height=nm(h), layers=["F.Cu"], net=net, uid=uid)
    if thru:
        one.kind, one.shape, one.drill, one.layers = "thru", "circle", nm(0.8), ["*.Cu", "*.Mask"]
    return m.BoardFootprint(name=uid, uid="f" + uid, x=nm(x), y=nm(y), pads=[one])


def track(uid, x1, y1, x2, y2, net="N", w=0.2, layer="F.Cu"):
    return m.Track(nm(x1), nm(y1), nm(x2), nm(y2), nm(w), layer, net, uid=uid)


def via(uid, x, y, net="N"):
    return m.Via(nm(x), nm(y), net=net, uid=uid)


def zone(uid, *boxes, net="N", layer="F.Cu"):
    filled = [[[(nm(a), nm(b)), (nm(c), nm(b)), (nm(c), nm(d)), (nm(a), nm(d))]] for a, b, c, d in boxes]
    return m.Zone(net=net, layers=[layer], outline=filled[:1], filled={layer: filled}, uid=uid)


def board(*things):
    made = m.new_design().board
    lists = {m.BoardFootprint: made.footprints, m.Track: made.tracks, m.Via: made.vias, m.Zone: made.zones}
    for one in things:
        lists[type(one)].append(one)
    return made


JOINED = {
    "cross": [pad("1", 10, 5), pad("2", 20, 5), pad("3", 15, 3), pad("4", 15, 7), track("a", 10, 5, 20, 5), track("b", 15, 3, 15, 7)],
    "tee": [pad("1", 10, 5), pad("2", 20, 5), pad("4", 15, 7), track("a", 10, 5, 20, 5, w=0.4), track("b", 15, 5.25, 15, 7)],
    "edge of the pad": [pad("1", 10, 5), pad("2", 20, 5), track("a", 10.55, 5, 20, 5)],
    "past the pad": [pad("1", 10, 5), pad("2", 20, 5), track("a", 5, 5, 20, 5)],
    "pad on pad": [pad("1", 10, 5), pad("2", 10.9, 5)],
    "pad at pad": [pad("1", 10, 5), pad("2", 11, 5)],
    "a hair": [pad("1", 5, 5), track("a", 5.599, 5, 20, 5)],
    "two vias": [pad("1", 10, 5), track("a", 10, 5, 14.8, 5), via("v", 15, 5), track("b", 15.3, 5, 20, 5, layer="B.Cu"),
                 via("w", 20.35, 5), pad("2", 20.35, 5)],
    "plated hole": [pad("1", 10, 5, w=1.6, thru=True), track("a", 10.7, 5, 15, 5, layer="B.Cu"), track("b", 10.7, 5, 15, 5)],
    "a lone island": [pad("1", 5, 5), zone("z", (10, 4, 15, 6))],
    "pour": [pad("1", 5, 5), pad("2", 19, 5), zone("z", (4, 4, 20, 6))],
}
OPEN = {
    "two tracks": [track("a", 5, 5, 10, 5), track("b", 15, 5, 20, 5)],
    "round end only touches": [pad("1", 5, 5), track("a", 5.6, 5, 20, 5)],
    "one micrometre": [pad("1", 5, 5), track("a", 5.601, 5, 20, 5)],
    "lone via": [pad("1", 5, 5), via("v", 10, 5)],
    "two islands": [pad("1", 5, 5), pad("2", 19, 5), zone("z", (4, 4, 14, 6), (15, 4, 20, 6))],
    "one of two islands": [pad("1", 5, 5), pad("2", 19, 5), zone("z", (10, 4, 14, 6), (15, 4, 20, 6))],
    "other layer": [pad("1", 5, 5), track("a", 5, 5, 9, 5, layer="B.Cu")],
}


@pytest.mark.parametrize("name", JOINED)
def test_joined(name):
    assert Connections(board(*JOINED[name])).airwires() == []


@pytest.mark.parametrize("name", OPEN)
def test_open(name):
    made = Connections(board(*OPEN[name]))
    assert made.open_count == 1 and made.airwires()[0][0] == "N"


def test_an_airwire_goes_the_short_way_between_the_two_things():
    made = Connections(board(pad("1", 0, 0), pad("2", 10, 0), pad("3", 13, 0), pad("x", 5, 5, net="M"), pad("y", 5, 9, net="")))
    assert made.airwires() == [
        ("N", (nm(10), 0), (nm(13), 0), "2", "3"),
        ("N", (0, 0), (nm(10), 0), "1", "2"),
    ]
    assert made.clusters("N") == [["1"], ["2"], ["3"]] and made.clusters("nothing") == []


def test_an_update_gives_what_a_new_look_gives():
    pick = random.Random(7)
    things = [pad("p%d" % n, pick.uniform(0, 40), pick.uniform(0, 40), net="N%d" % (n % 5)) for n in range(40)]
    for n in range(80):
        x, y = pick.uniform(0, 40), pick.uniform(0, 40)
        things.append(track("t%d" % n, x, y, x + pick.uniform(-6, 6), y + pick.uniform(-6, 6), "N%d" % (n % 5), 0.4))
    things.append(zone("z", (0, 0, 9, 9), (20, 20, 30, 30), net="N1"))
    things += [via("v%d" % n, pick.uniform(0, 40), pick.uniform(0, 40), "N2") for n in range(9)]
    design = board(*things)
    kept = Connections(design)
    for turn in range(25):
        kind = turn % 5
        if kind == 0:
            one = pick.choice(design.footprints)
            one.x += nm(pick.uniform(-9, 9))
        elif kind == 1:
            one = design.tracks.pop(pick.randrange(len(design.tracks)))
        elif kind == 2:
            one = track("new%d" % turn, 1, 1, pick.uniform(0, 40), 30, "N%d" % (turn % 4))
            design.tracks.append(one)
        elif kind == 3:
            one = pick.choice(design.tracks)
            one.net = "N0"
        else:
            one = design.zones[0]
            one.net = "N%d" % (turn % 5)
        kept.update([one.uid])
        fresh = Connections(design)
        assert sorted(map(sorted, kept.clusters("N1"))) == sorted(map(sorted, fresh.clusters("N1")))
        for net in ("N0", "N1", "N2", "N3", "N4"):
            ways = [sorted(round(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5) for _n, a, b, *_u in c.airwires(net)) for c in (kept, fresh)]
            assert ways[0] == ways[1]


def test_the_tree_is_the_shortest_one():
    """Against the plain way: all pairs, sorted."""
    pick = random.Random(3)
    spots = [(pick.randrange(10**8), pick.randrange(10**8), n % 90) for n in range(300)]
    ways = sorted(((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2, p[2], q[2]) for i, p in enumerate(spots) for q in spots[:i] if p[2] != q[2])
    group, total = list(range(90)), 0.0
    for far, a, b in ways:
        a, b = group[a], group[b]
        if a != b:
            group = [b if g == a else g for g in group]
            total += far**0.5
    found = shortest_tree(spots, 90)
    assert len(found) == 89
    length = sum(((spots[a][0] - spots[b][0]) ** 2 + (spots[a][1] - spots[b][1]) ** 2) ** 0.5 for a, b in found)
    assert length == pytest.approx(total, rel=1e-9)


def test_dragging_a_part_of_a_big_board_is_quick():
    things = []
    for n in range(300):
        x, y = 4 * (n % 20), 4 * (n // 20)
        one = pad("a%d" % n, x, y, "GND")
        for k in range(1, 8):
            one.pads.append(m.Pad(number=str(k + 1), x=nm(0.4 * k), width=nm(0.2), height=nm(0.6), layers=["F.Cu"], net="S%d" % ((n * 7 + k) % 500), uid="a%d_%d" % (n, k)))
        things.append(one)
    design = board(*things)
    wires = Connections(design)
    assert wires.open_count > 1000
    best = 9.0
    for turn in range(5):
        design.footprints[150].x += nm(0.5)
        start = time.perf_counter()
        wires.update([design.footprints[150].uid])
        count = wires.open_count
        best = min(best, time.perf_counter() - start)
    assert count == Connections(design).open_count
    assert best < 0.1  # (some milliseconds; the limit leaves room for a busy machine)


def test_one_uid_twice_in_a_file():
    made = Connections(board(track("t", 0, 0, 5, 0), track("t", 0, 9, 5, 9), track("t", 5, 0, 9, 0)))
    assert made.open_count == 1
