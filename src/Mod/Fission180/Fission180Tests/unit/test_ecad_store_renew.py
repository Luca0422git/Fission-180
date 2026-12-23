# SPDX-License-Identifier: LGPL-2.1-or-later
"""store.load(texts, held): after an undo only the sections whose text is another one are read; the result is that of reading all."""

import itertools

import pytest

from fission180.ecad import board_ops, sch_ops, store, sync
from fission180.ecad import model as m

G = 2_540_000


def lamp():
    design = m.new_design("Lamp")
    for name, x in (("Resistor 0805", 10), ("LED 0805", 20)):
        sch_ops.place_part(design, name, x * G, 10 * G)
    sync.follow(design)
    return design


def another():
    """Every section says something else."""
    design = lamp()
    design.name, design.simulation = "Other", {"kind": "tran"}
    sch_ops.place_part(design, "Capacitor 0805", 40 * G, 10 * G)
    sch_ops.wire(design, [(0, 0), (5 * G, 0)])
    sync.follow(design)
    board_ops.set_class(design, "Wide", track=1_000_000)
    board = design.board
    board.title.title = "T"
    board.tracks.append(m.Track([(0, 0), (G, 0)], net="A") if "points" in m.Track.__dataclass_fields__ else m.Track())
    board.vias.append(m.Via())
    board.zones.append(m.Zone())
    board.graphics.append(m.Graphic("line", [(0, 0), (G, G)], layer="Edge.Cuts"))
    return design


@pytest.mark.parametrize("sections", [(name,) for name in store.NAMES] + list(itertools.combinations(store.NAMES, 2)) + [(), store.NAMES])
def test_the_same_as_reading_all(sections):
    old, new = store.dump(lamp()), store.dump(another())
    assert all(old[name] != new[name] for name in store.NAMES), [name for name in store.NAMES if old[name] == new[name]]
    held = store.load(old)
    texts = {**old, **{name: new[name] for name in sections}}
    made = store.load(texts, (held, dict(old)))
    assert store.dump(made) == store.dump(store.load(texts))
    assert store.dump(held) == old  # (what was held is left as it was)
    if "board_footprints" not in sections:
        assert made.board.footprints is held.board.footprints
