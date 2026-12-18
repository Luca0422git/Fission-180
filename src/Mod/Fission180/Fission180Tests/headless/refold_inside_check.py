# SPDX-License-Identifier: LGPL-2.1-or-later
"""sm-flat's Refold must fold a cut back from either face of the sheet, or say it cannot:
real FreeCAD without a window; Fission180Tests/unit/test_refold_inside_freecad.py runs it.

The case that failed (fix/ki-sheetmetal-plastic, 2026-12-18): a plate with flanges on two
edges that meet (a mitred corner, golden sheetmetal_weld_linear_folded's part), laid flat from
the bends' INSIDE face (the plate's top), the slivers between each bend's curved seam and its
straight chord cut on the flat (what Linear Weld cuts), Refold. The folded cut tools had
curves a hair off their cylinders (OpenCASCADE's boolean check: InvalidCurveOnSurface), and
the boolean silently cut nothing: the part came back unchanged.

Checks: the folded tools pass the boolean check; from the inside face the folded part loses
material (about what the flat lost); laid flat from the outside face it loses material too;
a refold whose boolean takes nothing although its tools reach into the part raises
UnfoldError (never a silent no-op). Prints "refold check OK|BAD <what>" and
"refold check done <n>".
"""

DONE = []


def _print(ok, what):
    DONE.append(ok)
    print("refold check %s %s" % ("OK" if ok else "BAD", what))


def _part():
    import FreeCAD as App

    from Fission180Tests.golden.builder import Builder

    doc = App.newDocument("refold_check")
    b = Builder(doc)
    for step in [
        {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [0, 0, 50, 30]}]},
        {"op": "sf_flange", "id": "f1", "kind": "base", "profile": "s1"},
        {
            "op": "sf_flange",
            "id": "f2",
            "kind": "edge",
            "edges": [[50, 15, 1], [25, 30, 1]],
            # Tear: the mitred corner as the Flange makes it, no relief cut (the rule's Round
            # relief is cut into folded corners since 2026-12-18)
            "options": {"height": 10, "override_corner_relief": True, "corner_shape": "tear"},
        },
    ]:
        b.run(step)
    return doc, b.shape().copy()


def _cut_over_the_seam(res, face):
    """The laid-flat part less the slivers between the two bends' curved seams at the corner
    (the mitre laid flat) and their straight chords: the polygon from where the seams start to
    where they end on the inside face's flat, (47.29289, 28) (48.29289, 30.26195) (50.26195,
    28.29289) (48, 27.29289) and the start lines' corner (48, 28) (what Linear Weld cut)."""
    import FreeCAD as App
    import Part

    s = 2 ** 0.5 / 2
    ba = 3.141592653589793 / 2 * 1.44
    z0 = res.shape.BoundBox.ZMin - 1.0
    pts = [
        App.Vector(48 - s, 28, z0),
        App.Vector(49 - s, 28 + ba, z0),
        App.Vector(48 + ba, 29 - s, z0),
        App.Vector(48, 28 - s, z0),
        App.Vector(48, 28, z0),
    ]
    prism = Part.Face(Part.makePolygon(pts + pts[:1])).extrude(App.Vector(0, 0, 3))
    return res.shape.cut(prism)


def main():
    import FreeCAD as App

    from fission180 import sheetmetal_unfold as uf

    doc, shape = _part()
    try:
        sides = {}
        for i, face in enumerate(shape.Faces, start=1):
            if face.Area > 1000 and abs(face.normalAt(0, 0).z) > 0.99:
                side = "inside" if face.BoundBox.ZMin > 0.5 else "outside"
                sides[side] = (uf.unfold(shape, "Face%d" % i, 0.44), face)
        _print(len(sides) == 2, "laid flat from both faces")
        for side in ("inside", "outside"):
            res, face = sides[side]
            after = _cut_over_the_seam(res, face)
            lost_flat = res.shape.Volume - after.Volume
            removed = res.shape.cut(after)
            folded_tools = []
            for fmap, slab in res.slabs:
                piece = removed.common(slab)
                if piece.Volume > 1e-6:
                    folded_tools += uf._fold_piece(fmap, piece, 1.0, 0.02)
            _print(
                bool(folded_tools) and all(uf._bop_ok(t) for t in folded_tools),
                "%s: the folded tools pass the boolean check" % side,
            )
            out = uf.refold(shape, res, after)
            lost = shape.Volume - out.Volume
            _print(
                0.5 * lost_flat < lost < 2.0 * lost_flat,
                "%s: the refold takes %.4f mm3 (the flat lost %.4f)" % (side, lost, lost_flat),
            )
        # the tools as they were before the fix (not repaired for the boolean): the refold
        # must refuse or cut, never return the part unchanged
        res, face = sides["inside"]
        real_ready = uf._boolean_ready
        try:
            uf._boolean_ready = lambda tool: tool
            after = _cut_over_the_seam(res, face)
            try:
                out = uf.refold(shape, res, after)
                _print(
                    shape.Volume - out.Volume > 1e-6,
                    "unrepaired tools: refused or cut (took %.4f)" % (shape.Volume - out.Volume),
                )
            except uf.UnfoldError as exc:
                _print("could not be folded back" in str(exc), "unrepaired tools refused: %s" % exc)
        finally:
            uf._boolean_ready = real_ready
    finally:
        App.closeDocument(doc.Name)
    print("refold check done %d" % len(DONE))
