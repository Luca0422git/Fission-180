# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a step picked is remembered as the whole timeline operation left it (real FreeCAD, no
window; run by Fission180Tests/unit/test_picks_operation_freecad.py). Prints "picks check BAD
<what>" for every failed check and "picks check done <n>" at the end.

During an operation the picks are not noted at each recompute, only once it has settled
(timeline_ops.recompute_kept). Moving a step can recompute once more after that (a blend that
fails at its new place becomes Fission 180's own: _rescue_blends): what was computed then was
never noted, so a pick lost later was looked for where it had been half way through the move.
"""

import json

import FreeCAD as App

_count = [0]


def _print(ok, what, detail=""):
    _count[0] += 1
    print("\npicks check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail), flush=True)


def _height(step):
    """The height (z) the memory has for the step's picked edge."""
    from fission180 import picks

    rows = json.loads(getattr(step, picks.PICKS, "") or "{}").get("Base") or []
    return rows[0][2]["c"][2] if rows else None


def main():
    from fission180 import doc_epoch, picks, timeline_ops

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    doc = App.newDocument("PicksOperation")
    try:
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 30, 10
        doc.recompute()
        top = next(
            "Edge%d" % i
            for i, e in enumerate(box.Shape.Edges, 1)
            if all(abs(v.Z - 10) < 1e-6 and abs(v.Y) < 1e-6 for v in e.Vertexes)
        )
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (box, [top])
        chamfer.Size = 2
        doc.recompute()
        _print(_height(chamfer) == 10.0, "the picked edge is noted where it is", _height(chamfer))

        @timeline_ops._picks_paused
        def operation(design):
            timeline_ops.recompute_kept(design)
            box.Height = 14  # (as a step rescued at its new place changes the part after it)
            timeline_ops.recompute(design)

        operation(doc)
        _print(_height(chamfer) == 14.0, "...and as the operation left it", _height(chamfer))
        _print(not picks.operating(doc), "the operation is over")
    finally:
        App.closeDocument(doc.Name)
    print("\npicks check done %d" % _count[0], flush=True)
