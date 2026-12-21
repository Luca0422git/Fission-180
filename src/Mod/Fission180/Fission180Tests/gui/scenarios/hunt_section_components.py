# SPDX-License-Identifier: LGPL-2.1-or-later
"""Section Analysis on components that stand somewhere else than they were modelled (bug hunt
2026-12-21), and the colour of the cut.

drawing_fixtures.assembly: the Plate 80 x 50 x 8 and the Post 20 x 20 x 30 (made at x 30..50,
y 15..35, z 8..38), each in its own component; the Post's component then moved 60 along X and 5
up. The cut is the XZ plane moved to y = 25: it passes through both.

  A  the cut faces drawn: the Plate's x 0..80, z 0..8 (640 mm2) and the Post's where the Post
     stands, x 90..110, z 13..43 (600 mm2); the Post's was drawn where it was modelled
  B  the Post's component moved again, 10 along X: its cut face goes along
  C  the component turned 90 degrees about Z round its own origin: the Post stands at
     x -35..-15, y 30..50, past the cut: no cut face; Ctrl+Z: back
  D  a red Appearance given to the Post's body: its cut face is red (From Body), the Plate's
     keeps its own colour
  E  the Post's component hidden with its eye: only the Plate's cut face; shown: both
"""

import FreeCAD as App

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import drawing_fixtures as fx
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
RED = (0.9, 0.1, 0.1)
st = {}


def new_design():
    s.new_design("SectionComponents")()
    doc = App.ActiveDocument
    (_plate, st["plate"]), (st["post_part"], st["post"]) = fx.assembly(doc)
    st["post_part"].Placement.Base = V(60, 0, 5)
    doc.recompute()
    from fission180 import section, section_ui

    doc.openTransaction("Section Analysis")
    plane = [o for o in doc.Objects if getattr(o, "Role", "") == "XZ_Plane"][0]
    st["cut"] = section.make(doc, (plane, ""), {"distance": 25.0})
    section_ui.make_view(st["cut"])
    doc.recompute()
    y = st["cut"].CutPlacement.Base.y
    if abs(y - 25) > 1e-6:  # (that plane looks along -Y)
        section.update(st["cut"], (plane, ""), {"distance": -25.0})
        doc.recompute()
    doc.commitTransaction()
    h.fit()


def drawn():
    """[(x min, x max, z min, z max, colour)] of the cut faces on the screen, left to right."""
    from pivy import coin

    found = []
    content = st["cut"].ViewObject.Proxy.content
    for i in range(content.getNumChildren()):
        part = content.getChild(i)
        if not part.isOfType(coin.SoSeparator.getClassTypeId()):
            continue
        nodes = [part.getChild(k) for k in range(part.getNumChildren())]
        if not any(n.isOfType(coin.SoIndexedFaceSet.getClassTypeId()) for n in nodes):
            continue
        points = [
            p.getValue()
            for n in nodes
            if n.isOfType(coin.SoCoordinate3.getClassTypeId())
            for p in n.point.getValues()
        ]
        colour = [
            n.diffuseColor[0].getValue()
            for n in nodes
            if n.isOfType(coin.SoMaterial.getClassTypeId())
        ][0]
        xs, zs = [p[0] for p in points], [p[2] for p in points]
        found.append((min(xs), max(xs), min(zs), max(zs), tuple(round(c, 2) for c in colour)))
    return sorted(found)


def boxes():
    return [tuple(round(c, 2) for c in face[:4]) for face in drawn()]


PLATE = (0.0, 80.0, 0.0, 8.0)


def shows(what, *want):
    def check():
        h.check(what, boxes() == sorted(want), boxes())

    return check


def b_move():
    doc = App.ActiveDocument
    doc.openTransaction("Move")
    st["post_part"].Placement.Base = V(70, 0, 5)
    doc.commitTransaction()
    doc.recompute()


def c_turn():
    doc = App.ActiveDocument
    doc.openTransaction("Turn")
    st["post_part"].Placement = App.Placement(V(0, 0, 0), App.Rotation(V(0, 0, 1), 90))
    doc.commitTransaction()
    doc.recompute()


def c_undo():
    ins.undo()


def d_red():
    from fission180 import appearance

    doc = App.ActiveDocument
    st["before"] = {face[:4]: face[4] for face in drawn()}
    doc.openTransaction("Appearance")
    appearance.set_body(st["post"], appearance.custom(RED))
    doc.commitTransaction()
    doc.recompute()


def d_is_red():
    now = {tuple(round(c, 2) for c in f[:4]): f[4] for f in drawn()}
    h.check("D the Post's cut face is red", now.get((100.0, 120.0, 13.0, 43.0)) == RED, now)
    plate = [f[4] for f in drawn() if f[1] < 90]
    was = [c for f, c in st["before"].items() if f[1] < 90]
    h.check("D the Plate's as before", plate == was, (plate, was))


def e_eye():
    ins.eye("Post")


h.run(
    "hunt_section_components",
    [
        new_design,
        shows("A both cut where they stand", PLATE, (90.0, 110.0, 13.0, 43.0)),
        b_move,
        shows("B the Post moved: its cut face too", PLATE, (100.0, 120.0, 13.0, 43.0)),
        c_turn,
        shows("C turned out of the cut", PLATE),
        c_undo,
        shows("C Ctrl+Z", PLATE, (100.0, 120.0, 13.0, 43.0)),
        d_red,
        d_is_red,
        e_eye,
        shows("E the Post hidden", PLATE),
        e_eye,
        shows("E shown again", PLATE, (100.0, 120.0, 13.0, 43.0)),
    ],
    paced_by="state",
)
