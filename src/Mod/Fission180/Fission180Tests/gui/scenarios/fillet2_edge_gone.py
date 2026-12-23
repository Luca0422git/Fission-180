# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Variable set of three top edges in a row, 1 to 4 mm, whose middle edge an earlier edit took away: the
step is yellow and the two others keep their radii. Its dialog, opened from the timeline, shows them
as two sets with the radii they have, and OK changes nothing on the part but the warning.

The plate is 80 x 50 x 12: the edges are 80 + 50 + 80 long, so the corners have 1 + 3 x 80 / 210 and
1 + 3 x 130 / 210. The part itself is measured without a window (headless/edits_kept_check.py)."""

import FreeCAD as App

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h

s = {}
SETS = [(1.0, 1 + 3 * 80 / 210.0), (1 + 3 * 130 / 210.0, 4.0)]


def make():
    from Fission180Tests.golden.builder import Builder
    from Fission180Tests.headless import edits_kept_check as kept

    from fission180 import timeline_ops

    doc = App.newDocument("EdgeGone")
    builder = Builder(doc)
    varied = {"radius_type": "variable", "start": 1, "end": 4}
    tops = {"any_of": [kept.TOPS[side] for side in ("front", "right", "back")]}
    for step in (
        kept.sketch("s1", "XY", [{"polyline": [[0, 0], [80, 0], [80, 50], [0, 50]]}]),
        kept.extrude("e1", "s1", 12, "new_body"),
        {"op": "fillet_sets", "id": "b1", "kind": "fillet", "sets": [dict(varied, edges=tops)]},
    ):
        builder.run(step)
    kept._side_broken(builder.objects["s1"], "right")
    timeline_ops.recompute(doc)
    s["step"], s["volume"] = builder.objects["b1"], builder.body.Shape.Volume
    h.fit()


def warned():
    from fission180 import timeline_ops

    kind, said = timeline_ops.problem(s["step"])
    h.check("yellow, and says which edge", kind == "warning" and "1 of its 3 edges" in said, said)
    b.timeline_double_click(b.timeline_titles()[-1], click_first=True)


def opened():
    panel = b.blend_panel()
    if not h.check("its dialog", panel is not None and not panel.created):
        return
    rows = panel.spec["sets"]
    sizes = [(row["radius_type"], row["start"], row["end"], row["points"]) for row in rows]
    right = len(rows) == 2 and all(
        kind == "variable" and not points and abs(a - x) < 1e-5 and abs(z - y) < 1e-5
        for (kind, a, z, points), (x, y) in zip(sizes, SETS)
    )
    h.check("two sets with the radii they have", right, sizes)
    h.check("one edge each", [len(group) for group in panel.groups] == [1, 1], panel.groups)
    h.check("the first row says it", "1 → 2.14" in panel._row_text(0), panel._row_text(0))
    h.task_button("OK")


def the_same():
    from fission180 import timeline_ops

    volume = s["step"].Document.getObject(s["step"].Name).Shape.Volume
    h.check("the part is as it was", abs(volume - s["volume"]) < 0.1, (volume, s["volume"]))
    h.check("no warning any more", timeline_ops.problem(s["step"]) == ("", ""))


h.run("fillet2_edge_gone", [make, warned, opened, the_same], paced_by="state")
