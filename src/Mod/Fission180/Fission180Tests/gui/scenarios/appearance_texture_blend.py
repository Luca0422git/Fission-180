# SPDX-License-Identifier: LGPL-2.1-or-later
"""A pattern runs over a rounded edge without a jump (Automatic): leather on a block whose top
edges are rounded (r 4). Real input.

  A  "Carbon fibre, twill" dropped on the block, OK: the pattern is drawn in more than one
     layer (projections along the body's axes), blended on the rounds (some corners show a
     part of a layer, not all or nothing), and wherever two triangles meet (on a face, or
     where a round meets the top or a side) every layer shows the same spot of the pattern
     as strongly on both sides. The screen shows the weave on the round too.
"""

import FreeCAD as App

from Fission180Tests.gui import analysis_steps as an
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import looks_steps as k

V = App.Vector
state = {}


def body():
    return s.bodies()[0]


def jumps():
    """(the largest jump, how many shared points were compared): per layer, the spot of the
    pattern (repeats; whole repeats apart look alike) and how strongly it shows."""
    from fission180 import appearance_draw

    seen = {}
    for point, uv, layer, alpha in appearance_draw.drawn_points(body().Tip):
        seen.setdefault((tuple(round(c, 4) for c in point), layer), []).append((uv, alpha))
    worst, pairs = 0.0, 0
    for items in seen.values():
        for i in range(1, len(items)):
            (uva, aa), (uvb, ab) = items[0], items[i]
            pairs += 1
            worst = max(worst, abs(aa - ab))
            if min(aa, ab) > 0.01:
                for x, y in zip(uva, uvb):
                    gap = abs(x - y) % 1.0
                    worst = max(worst, min(gap, 1.0 - gap))
    return worst, pairs


def a_open():
    h.click_empty()
    state["flat"] = k.roughness(an.FRONT_ROUND, half=12)
    k.open_appearance()


def a_drop():
    k.drop_look("Carbon fibre, twill", an.TOP_FACE)


def a_ok():
    h.task_button("OK")


def a_blended():
    from fission180 import appearance_draw

    points = appearance_draw.drawn_points(body().Tip)
    layers = {p[2] for p in points}
    partial = [p for p in points if 0.1 < p[3] < 0.9]
    h.check("drawn in more than one layer", len(layers) >= 3, sorted(layers))
    h.check("blended on the rounds", len(partial) >= 10, len(partial))
    worst, pairs = jumps()
    h.check("no jump anywhere two triangles meet", worst < 0.02 and pairs >= 100, (worst, pairs))
    h.click_empty()
    rough = k.roughness(an.FRONT_ROUND, half=12)
    h.check("the weave shows on the round", rough > state["flat"] + 0.3, (rough, state["flat"]))
    h.shot("A-carbon-on-rounds")


h.run(
    "appearance_texture_blend",
    [s.new_design("TextureBlend")]
    + an.filleted_block_steps("block")
    + [a_open, a_drop, a_ok, a_blended],
    paced_by="state",
)
