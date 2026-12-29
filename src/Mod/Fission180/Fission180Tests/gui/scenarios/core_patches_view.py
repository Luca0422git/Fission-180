# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled 3D view and drawings (docs/fission180/core-patches.md
#38, #43, #47 and #48), on the running program; on a program built before them only the results are
checked.

  A  a body with a round part, asked to show itself: a closed drawing, as large as its last step's
  B  triangles that are right stay: drawn again, the view uses the ones the shape has
  C  a hole more: the drawing is closed again, so new and old triangles meet
  D  Undo and Redo: the drawing of each shape
  E  another accuracy asked for: new triangles
  F  a hidden sketch: its areas are drawn when it is shown, as they are then
  G  the box around an object: measured when it is shown, and right then
  H  a drawing sheet: a view of four times as many lines takes about four times as long"""

import collections
import math

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.headless.core_patches_check import _least, built

V = App.Vector
st = {}


def drawn(obj):
    """(points, triangles, edges of triangles without a neighbour) of what the view draws."""
    from pivy import coin

    root = obj.ViewObject.RootNode
    points = faces = None
    for child in (root.getChild(i) for i in range(root.getNumChildren())):
        if points is None and child.isOfType(coin.SoCoordinate3.getClassTypeId()):
            points = child
        elif child.isOfType(coin.SoSwitch.getClassTypeId()):
            for mode in (child.getChild(i) for i in range(child.getNumChildren())):
                if faces is None and mode.getName().getString() == "FlatRoot":
                    search = coin.SoSearchAction()
                    search.setType(coin.SoType.fromName(coin.SbName("SoBrepFaceSet")))
                    search.setSearchingAll(True)
                    search.apply(mode)
                    faces = search.getPath().getTail()
    corners = [tuple(round(c, 4) for c in p.getValue()) for p in points.point.getValues()]
    index = list(faces.coordIndex.getValues())
    sides = collections.Counter()
    triangles = [index[i : i + 3] for i in range(0, len(index) - 3, 4)]
    for triangle in triangles:
        a, b, c = (corners[i] for i in triangle)
        for side in ((a, b), (b, c), (c, a)):
            if side[0] != side[1]:
                sides[side] += 1
    alone = sum(1 for (a, b), n in sides.items() if sides.get((b, a), 0) != n)
    return len(corners), len(triangles), alone


def shown_itself():
    """What the body draws when it is asked to show itself, not its last step."""
    body = App.ActiveDocument.Body
    body.ViewObject.DisplayModeBody = "Tip"
    result = drawn(body)
    body.ViewObject.DisplayModeBody = "Through"
    return result


def areas(sketch):
    """The box of the filled areas a sketch draws, in whole millimetres; None when there are none."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName(coin.SbName("SoSketchFaces")))
    search.setSearchingAll(True)
    search.apply(sketch.ViewObject.RootNode)
    path = search.getPath()
    if path is None:
        return "no node"
    node = path.getTail()
    points = [
        p.getValue()
        for i in range(node.getNumChildren())
        if node.getChild(i).isOfType(coin.SoCoordinate3.getClassTypeId())
        for p in node.getChild(i).point.getValues()
    ]
    if len(points) < 3:
        return None
    return tuple(round(f(p[i] for p in points)) for f in (min, max) for i in (0, 1))


def pocket(name, x, y, radius):
    body = App.ActiveDocument.Body
    ring = body.newObject("Sketcher::SketchObject", name + "Sketch")
    ring.Placement.Base = V(0, 0, 10)
    ring.addGeometry(Part.Circle(V(x, y), V(0, 0, 1), radius), False)
    ring.Visibility = False
    hole = body.newObject("PartDesign::Pocket", name)
    hole.Profile = ring
    hole.Type = 1
    return hole


def a_body():
    doc = App.newDocument("Triangles")
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    sketch = body.newObject("Sketcher::SketchObject", "Sketch")
    p = [V(0, 0), V(60, 0), V(60, 40), V(0, 40)]
    sketch.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
    sketch.Visibility = False
    pad = body.newObject("PartDesign::Pad", "Pad")
    pad.Profile = sketch
    pad.Length = 10
    doc.recompute()
    upright = [
        "Edge%d" % (i + 1)
        for i, e in enumerate(pad.Shape.Edges)
        if abs(e.Vertexes[0].Z - e.Vertexes[-1].Z) > 1
    ]
    rounds = body.newObject("PartDesign::Fillet", "Rounds")
    rounds.Base = (pad, upright)
    rounds.Radius = 8
    doc.recompute()
    for i in range(3):
        pocket("Hole%d" % i, 15 + 12 * i, 14, 4)
        doc.recompute()
    h.fit()


def a_look():
    doc = App.ActiveDocument
    body, tip = shown_itself(), drawn(doc.Hole2)
    h.check("A the body's drawing is closed", body[1] > 100 and body[2] == 0, body)
    h.check("A its last step is drawn alike", tip == body, "%s %s" % (tip, body))
    same = all(a.isPartner(b) for a, b in zip(doc.Hole2.Shape.Faces, doc.Body.Shape.Faces))
    h.check("A the body has its last step's faces", same or not built("2026/12/29"))


def b_kept():
    """Triangles a little coarser than the view would make them: right for OpenCASCADE (within a tenth), but
    another number than fresh ones."""
    import MeshPart

    tip = App.ActiveDocument.Hole2
    vp = tip.ViewObject
    fine = vp.Deviation
    box = tip.Shape.copy(False).BoundBox
    asked = (box.XLength + box.YLength + box.ZLength) / 300.0 * fine
    angle = math.radians(vp.AngularDeflection)

    def make(shape, more):
        shape.tessellate(10 * asked, True)  # (far too coarse: all are made anew)
        return MeshPart.meshFromShape(
            Shape=shape, LinearDeflection=asked * more, AngularDeflection=angle, Relative=False
        ).CountFacets

    counts = {more: make(tip.Shape.copy(), more) for more in (1.0, 1.02, 1.04, 1.06, 1.08)}
    other = [more for more, n in counts.items() if n != counts[1.0]]
    if not other:
        return h.check("B an accuracy with another number of triangles", False, counts)
    make(tip.Shape, other[-1])
    vp.Deviation = fine * 1.001
    now = drawn(tip)
    h.check(
        "B triangles that are right stay",
        now[1] == counts[other[-1]] or not built("2026/12/29"),
        "%s, made %s" % (now, counts),
    )
    h.check("B and the drawing is closed", now[2] == 0, now)
    tip.Shape.tessellate(10 * asked, True)  # (the view's own again for the steps that follow)
    vp.Deviation = fine


def c_hole():
    doc = App.ActiveDocument
    st["before"] = shown_itself()
    doc.openTransaction("One more hole")
    pocket("Hole3", 44, 27, 5)
    doc.recompute()
    doc.commitTransaction()


def c_look():
    st["after"] = shown_itself()
    h.check("C new and old triangles meet", st["after"][2] == 0, st["after"])
    h.check("C there are more of them", st["after"][1] > st["before"][1], st)


def d_undo():
    Gui.runCommand("Std_Undo")


def d_undone():
    now = shown_itself()
    h.check("D undone: the drawing before", now == st["before"], "%s %s" % (now, st))
    Gui.runCommand("Std_Redo")


def d_redone():
    now = shown_itself()
    h.check("D done again: the drawing after", now == st["after"], "%s %s" % (now, st))


def e_finer():
    vp = App.ActiveDocument.Body.ViewObject
    was = vp.Deviation
    vp.Deviation = was / 8
    fine = shown_itself()
    vp.Deviation = was
    back = shown_itself()
    h.check("E finer when asked", fine[1] > 1.3 * back[1] and fine[2] == 0, (fine, back))


def f_sketch():
    doc = App.ActiveDocument
    sketch = doc.Hole1Sketch
    sketch.MakeInternals = True
    doc.recompute()
    hidden = areas(sketch)
    h.check("F a hidden sketch draws no areas", hidden is None or not built("2026/12/29"), hidden)
    sketch.Visibility = True
    h.check("F shown: its area", areas(sketch) == (23, 10, 31, 18), areas(sketch))
    sketch.Visibility = False
    sketch.Geometry = [Part.Circle(V(27, 14), V(0, 0, 1), 5)]
    doc.recompute()
    sketch.Visibility = True
    h.check(
        "F changed while hidden: the area it has now",
        areas(sketch) == (22, 9, 32, 19),
        areas(sketch),
    )
    sketch.Visibility = False


def box(obj):
    """The box drawn around an object (the BoundingBox of its view), as (size in X, Y, Z)."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName("BoundingBox")
    search.setSearchingAll(True)
    search.apply(obj.ViewObject.RootNode)
    if search.getPath() is None:
        return None
    node = search.getPath().getTail()
    low, high = (
        [float(v) for v in node.getField(name).get().getString().split()]
        for name in ("minBounds", "maxBounds")
    )
    return tuple(round(b - a, 2) for a, b in zip(low, high))


def g_box():
    doc = App.ActiveDocument
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 20, 30
    doc.recompute()
    vp = block.ViewObject
    vp.BoundingBox = True
    first = box(block)
    h.check("G the box around the block", near(first, (10, 20, 30)), first)
    block.Length = 12
    doc.recompute()
    h.check("G made longer while its box is shown", near(box(block), (12, 20, 30)), box(block))
    vp.BoundingBox = False
    block.Length = 14
    doc.recompute()
    hidden = box(block)
    h.check(
        "G nothing measured for a box that is not shown",
        near(hidden, (12, 20, 30)) or not built("2026/12/29"),
        hidden,
    )
    vp.BoundingBox = True
    h.check("G shown again: as long as it is now", near(box(block), (14, 20, 30)), box(block))
    vp.BoundingBox = False
    block.Visibility = False


def near(size, want):
    """The box is that of the drawing's triangles or of the exact shape: a little room is right."""
    return size is not None and all(-0.01 < a - b < 0.5 for a, b in zip(size, want))


def h_sheet():
    doc = App.ActiveDocument
    page = doc.addObject("TechDraw::DrawPage", "Page")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    folder = App.getResourceDir() + "Mod/TechDraw/Templates/"
    page.Template.Template = folder + "Default_Template_A4_Landscape.svg"
    for number, rows in enumerate((4, 16)):
        plate = doc.addObject("Part::Feature", "Plate%d" % number)
        pins = [Part.makeCylinder(1, 4, V(4 * i, 4 * j, -1)) for i in range(8) for j in range(rows)]
        plate.Shape = Part.makeBox(40, 70, 2, V(-4, -4, 0)).cut(Part.makeCompound(pins))
        plate.Visibility = False
        view = doc.addObject("TechDraw::DrawViewPart", "View%d" % number)
        page.addView(view)
        view.Source = [plate]
        view.Direction = V(1, -2, 3)
        view.X = 80 + 100 * number
    doc.recompute()
    page.ViewObject.doubleClicked()


def groups():
    """The graphics items of the two views, the one with fewer lines first."""
    import shiboken6
    import TechDrawGui

    page = App.ActiveDocument.Page
    scene = TechDrawGui.getSceneForPage(page) if page.ViewObject.isVisible() else None
    if scene is None:
        return []
    if not isinstance(scene, QtWidgets.QGraphicsScene):
        scene = shiboken6.wrapInstance(shiboken6.getCppPointer(scene)[0], QtWidgets.QGraphicsScene)
    items = sorted((len(i.childItems()), n) for n, i in enumerate(scene.items()))
    return [count for count, _n in items if count > 100]


h_sheet.done = lambda: len(groups()) == 2
h_sheet.done_what = "the lines of both views on the sheet"


def h_look():
    doc = App.ActiveDocument
    few, many = groups()
    times = [_least(view.requestPaint) for view in (doc.View0, doc.View1)]
    said = "%d and %d lines, %.1f times the time" % (few, many, times[1] / times[0])
    print("[Fission 180] core_patches_view: H " + said, flush=True)
    h.check(
        "H time grows as the lines do, not as their square",
        times[1] / times[0] < 2.0 * many / few or not built("2026/12/29"),
        said,
    )


h.run(
    "core_patches_view",
    [
        a_body,
        a_look,
        b_kept,
        c_hole,
        c_look,
        d_undo,
        d_undone,
        d_redone,
        e_finer,
        f_sketch,
        g_box,
        h_sheet,
        h_look,
    ],
    paced_by="state",
)
