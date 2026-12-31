# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fillet: a second size typed while the first one's largest size that fits is still being looked
for (the independent verifier, 2026-12-16, found it on Chamfer Two Distances, Fillet Asymmetric
"Distances 50 mm and 2 mm are too big here" and Variable, Start 50 then End 1: the box kept 50,
the red text stayed, OK did nothing). Only real input.

On the front top edge of a 100 x 100 x 5 plate (Constant: and on its back top edge, in a second
selection set), at each gap of blend_race_steps (before the first preview, the search started,
two builds in, the search ended; Variable: while the first is still tried in the program beside):

  * Constant, two sets: set 1's Radius 50, then set 2's Radius 2 (the sets picked with Up /
    Down in the list): set 1 held at the largest radius that fits, "Set 1 Radius: 50 mm does
    not fit: limited to ...", two rounds of the sizes shown;
  * Variable: Start Radius 50, then End Radius 1 (the value it had); and Start Radius 50, then
    the radius of a point Add Point made, 2;
  * Asymmetric: Distance 1 = 50, then Distance 2 = 2; and Distance 1 = 50, then Distance 2 =
    150 (both past what fits: both held, one after the other, the note names both);

every time: no red text, OK not greyed, and OK makes the sizes the dialog shows (a round of
radius r along the 100 mm edge takes (1 - pi/4) r^2 x 100; an asymmetric one (1 - pi/4) d1 d2 x
100)."""

from Fission180Tests.gui import blend_race_steps as r
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h


def radius(p):
    return p.radius


def start_radius(p):
    return p.start_field


def end_radius(p):
    return p.end_field


def point_radius(p):
    return p.point_rows[0][1]


def distance1(p):
    return p.distance1_field


def distance2(p):
    return p.distance2_field


def radius_type(label):
    def setup(p):
        b.choose(p.radius_type, label)

    return setup


def variable_with_point(p):
    if b.choose(p.radius_type, "Variable"):
        b.click_widget(p.add_point_button)


def plus(p):
    b.click_widget(p.add_row_button)


def second_edge(p):
    h.check("set 2 is the current one", p.active == 1 and not p.refs, (p.active, p.refs))
    h.click_edge(r.BACK)


def point_made(p):
    h.check("Add Point made a radius point", len(p.point_rows) == 1, len(p.point_rows))


CASES = [
    r.Case(
        "fillet two sets",
        "Fillet",
        (0, "radius", "Set 1 Radius", radius, "50"),
        (1, "radius", "Set 2 Radius", radius, "2"),
        plus,
        more=second_edge,
        removed=lambda r1, r2: (r.spandrel_area(r1) + r.spandrel_area(r2)) * r.DEEP,
    ),
    r.Case(
        "fillet variable end",
        "Fillet",
        (0, "start", "Start Radius", start_radius, "50"),
        (0, "end", "End Radius", end_radius, "1"),
        radius_type("Variable"),
        gaps=r.GAPS + (r.TRIED,),
    ),
    r.Case(
        "fillet variable point",
        "Fillet",
        (0, "start", "Start Radius", start_radius, "50"),
        (0, "pt0", "Radius point 1", point_radius, "2"),
        variable_with_point,
        more=point_made,
        gaps=r.GAPS + (r.TRIED,),
    ),
    r.Case(
        "fillet asymmetric",
        "Fillet",
        (0, "distance", "Distance 1", distance1, "50"),
        (0, "distance2", "Distance 2", distance2, "2"),
        radius_type("Asymmetric"),
        removed=lambda d1, d2: r.spandrel_area(d1, d2) * r.DEEP,
    ),
    r.Case(
        "fillet asymmetric both",
        "Fillet",
        (0, "distance", "Distance 1", distance1, "50"),
        (0, "distance2", "Distance 2", distance2, "150"),
        radius_type("Asymmetric"),
        removed=lambda d1, d2: r.spandrel_area(d1, d2) * r.DEEP,
        both=True,
    ),
]

steps = r.plate_steps("FilletTypingRace")
for _case in CASES:
    for _gap in _case.gaps:
        steps += r.round_of(_case, _gap)

h.run("fillet_typing_race", steps, paced_by="state")
