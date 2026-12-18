# SPDX-License-Identifier: LGPL-2.1-or-later
"""A closed Brake Form lofted flange (a 40 mm square to a 30 mm circle, Face Number 4) ripped
Along Edge at one of its folds: real FreeCAD without a window;
Fission180Tests/unit/test_lofted_rip_freecad.py runs it.

The facets of a square-to-round fan out, so the fold's line on the outside skin does not run
parallel to the one on the inside skin; the Rip's old slot around the inside line left a
bridge of sheet near the fold's ends, the part stayed closed and laid out from an outside
face it was refused ("closes on itself"). Checks: near both ends and in the middle the
part's section is one wire (an open C, not a ring's two loops); the part lays flat from the
front facet's inside face and from its outside face, the two flats within 0.5 % of each
other (the profiles' planes cut the sheet at a slant, so the two faces' outlines differ a
little). (A box corner's rip, whose skins' lines run parallel, keeps the old slot: golden
sm_flat_rip_tube and the other rip models.) Prints "lofted rip check OK|BAD <what>" and "lofted rip check done <n>".
"""

DONE = []


def _print(ok, what):
    DONE.append(ok)
    print("lofted rip check %s %s" % ("OK" if ok else "BAD", what))


def main():
    import FreeCAD as App

    from Fission180Tests.golden.builder import Builder
    from fission180 import sheetmetal_unfold as uf

    doc = App.newDocument("lofted_rip_check")
    try:
        b = Builder(doc)
        for step in [
            {"op": "sketch", "id": "s1", "plane": "XY", "geometry": [{"rect": [-20, -20, 20, 20]}]},
            {
                "op": "sketch",
                "id": "s2",
                "plane": "XY",
                "offset": 30,
                "geometry": [{"circle": [0, 0, 15]}],
            },
            {
                "op": "sf_sm_lofted_flange",
                "id": "l1",
                "profile1": "s1",
                "profile2": "s2",
                "rule": "Steel (mm)",
                "options": {"forming": "brake", "control": "facet_number", "value": 4},
            },
            {
                "op": "sf_rip",
                "id": "r1",
                "type": "edge",
                "edge": {"type": "line", "parallel": [-5, 20, 30], "count": 1},
                "gap": 0.5,
            },
        ]:
            b.run(step)
        shape = b.shape()
        for z in (0.1, 15.0, 29.9):
            wires = shape.slice(App.Vector(0, 0, 1), z)
            _print(len(wires) == 1, "section at z %.1f: %d wire(s)" % (z, len(wires)))
        flats = {}
        for i, face in enumerate(shape.Faces, start=1):
            n = face.normalAt(0, 0)
            if face.Area > 300 and abs(n.x) < 1e-6 and n.y < -0.98:
                side = "outside" if n.z > 0 else "inside"
                try:
                    flats[side] = uf.unfold(shape, "Face%d" % i, 0.44, sharp_radius=1.0)
                except uf.UnfoldError as exc:
                    _print(False, "laid flat from the %s face: %s" % (side, exc))
        for side in ("inside", "outside"):
            if side in flats:
                _print(len(flats[side].bends) == 7, "%s face: 7 folds laid flat" % side)
        if len(flats) == 2:
            a, c = flats["inside"].shape.Volume, flats["outside"].shape.Volume
            _print(abs(a - c) < 0.005 * a, "both flats agree (%.3f, %.3f)" % (a, c))
    finally:
        App.closeDocument(doc.Name)
    print("lofted rip check done %d" % len(DONE))
