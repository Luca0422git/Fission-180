# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fission 180's changes in FreeCAD's compiled 3D view and drawings (docs/fission180/core-patches.md
#38, #43, #47, #48, #49, #52, #55 to #60, #62, #63, #65 and #73 to #75), on the running program; on a program
built before them only the results are checked.

  A  a body with a round part, asked to show itself: a closed drawing, as large as its last step's
  B  triangles that are right stay: drawn again, the view uses the ones the shape has; a thread drawn
     twice gets the same ones; a copy is drawn with the triangles that were copied with it
  C  a hole more: the drawing is closed again, so new and old triangles meet
  D  Undo and Redo: the drawing of each shape
  E  another accuracy asked for: new triangles
  F  a hidden sketch: its areas are drawn when it is shown, as they are then
  G  the box around an object: measured when it is shown, and right then
  H  a drawing sheet: a view of four times as many lines takes about four times as long; a line added
     to it is drawn alone, and the sheet looks as if all had been drawn again; the rectangle of a
     line is measured once; a sheet saved as a file is not computed again for it
  I  a design saved and opened: a body and its last step are one shape again, drawn alike, with the
     names, places and sizes the file has; opening is no change
  J  files in which a body is not quite its last step: each keeps the shape it was saved with
  K  buttons and menus are judged after a recompute, not in the middle, also when a step fails
  L  an event passes the parts of the scene where nobody listens; whoever listens there later, or is
     shown later, gets it
  M  a pick meets the same faces and edges, at the same places, as Coin's own shapes
  N  an object that shows nothing is passed by the drawing, and drawn once it shows something
  O  a watcher that names the properties it wants hears of these ones only
  P  the picture of a dimension's text stays on the graphics chip until the text changes
  Q  a slip of a script in the window (a tool number that is not there, half an emoji, an object that is
     not drawn) is an error message, and right calls do what they did
"""

import collections
import ctypes
import math
import os
import re

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

from fission180 import commands, drawing_print_ui
from Fission180Tests.gui import harness as h
from Fission180Tests.headless.core_patches_check import _least, built
from Fission180Tests.headless.wrong_arguments_check import patched

V = App.Vector
LIMIT_56 = 0.8  # (a miss: part of the time Coin's own shapes take)
LIMIT_57 = 2.0  # (a picture with 160,000 hidden parts, times one with none)
EDGE, POINT = 65536 + 19, 65536 + 33  # (TechDrawGui::UserType: QGIEdge, QGIVertex)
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


def meshed(shape, asked, more, angle):
    """Makes the triangles of a shape anew, `more` times as coarse as asked for: how many."""
    import MeshPart

    shape.tessellate(10 * asked, True)  # (far too coarse: all are made anew)
    return MeshPart.meshFromShape(
        Shape=shape, LinearDeflection=asked * more, AngularDeflection=angle, Relative=False
    ).CountFacets


def b_kept():
    """Triangles a little coarser than the view would make them: right for OpenCASCADE (within a tenth), but
    another number than fresh ones."""
    tip = App.ActiveDocument.Hole2
    vp = tip.ViewObject
    fine = vp.Deviation
    box = tip.Shape.copy(False).BoundBox
    asked = (box.XLength + box.YLength + box.ZLength) / 300.0 * fine
    angle = math.radians(vp.AngularDeflection)
    counts = {
        more: meshed(tip.Shape.copy(), asked, more, angle) for more in (1.0, 1.02, 1.04, 1.06, 1.08)
    }
    other = [more for more, n in counts.items() if n != counts[1.0]]
    if not other:
        return h.check("B an accuracy with another number of triangles", False, counts)
    st["coarser"] = (asked, other[-1], angle)
    meshed(tip.Shape, *st["coarser"])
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


def b_copy():
    """A copy that is made with the triangles of a drawn shape (each linked copy of a part is one): the view
    uses them, a number that fresh ones do not have."""
    doc = App.ActiveDocument
    shape = doc.Hole2.Shape.copy()
    count = meshed(shape, *st["coarser"])
    for geometry in (True, False):
        copied = doc.addObject("Part::Feature", "Copied")
        copied.ViewObject.Deviation = doc.Hole2.ViewObject.Deviation
        copied.ViewObject.AngularDeflection = doc.Hole2.ViewObject.AngularDeflection
        copied.Shape = shape.copy(geometry, True)
        now = drawn(copied)
        kept = now[1] == count or not built("2026/12/29 23:02")
        h.check("B a copy brings its triangles", kept, (geometry, now, count))
        h.check("B and its drawing is closed", now[2] == 0, now)
        doc.removeObject(copied.Name)


def b_twice():
    """A shape whose triangles take less room than its free surfaces are measured with: a wide thread."""
    doc = App.ActiveDocument
    ridge = Part.makeHelix(4, 12, 10)
    side = Part.Wire([Part.Edge(Part.Circle(V(10, 0, 0), V(0, 1, 0), 1.5))])
    thread = doc.addObject("Part::Feature", "Thread")
    thread.Shape = ridge.makePipeShell([side], True, True)
    vp = thread.ViewObject
    first = drawn(thread)
    fine = vp.Deviation
    vp.Deviation = fine * 1.001
    h.check(
        "B a thread drawn again: the same triangles",
        drawn(thread) == first or not built("2026/12/29 14:50"),
        "%s %s" % (first, drawn(thread)),
    )
    doc.removeObject("Thread")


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


def sheet(page=None):
    """What is drawn on the sheet, as Qt's scene, or None."""
    import shiboken6
    import TechDrawGui

    page = page or App.ActiveDocument.Page
    scene = TechDrawGui.getSceneForPage(page) if page.ViewObject.isVisible() else None
    if scene is None or isinstance(scene, QtWidgets.QGraphicsScene):
        return scene
    return shiboken6.wrapInstance(shiboken6.getCppPointer(scene)[0], QtWidgets.QGraphicsScene)


def views(page=None):
    """The graphics items of the two views, the one with fewer lines first."""
    scene = sheet(page)
    found = [(len(i.childItems()), n, i) for n, i in enumerate(scene.items() if scene else [])]
    return [item for count, _n, item in sorted(found, key=lambda f: f[:2]) if count > 100]


def groups():
    """How many graphics items each of the two views has."""
    return [len(item.childItems()) for item in views()]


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


def h_line():
    """A line, a circle and an arc more: what was there stays, and it looks as if all was drawn again."""
    view, item = App.ActiveDocument.View1, views()[1]
    mark = 0x46180

    def look():
        place = item.sceneBoundingRect()
        picture = QtGui.QImage(900, 900, QtGui.QImage.Format_RGB32)
        picture.fill(QtGui.QColor("white"))
        painter = QtGui.QPainter(picture)
        item.scene().render(painter, QtCore.QRectF(0, 0, 900, 900), place)
        painter.end()
        levels = collections.Counter(round(child.zValue(), 3) for child in item.childItems())
        return bytes(picture.constBits()), levels

    before, tags = look()[0], []
    red = (1.0, 0.0, 0.0, 1.0)
    for what, make in (
        ("line", lambda: view.makeCosmeticLine(V(-15, -20, 0), V(12, 18, 0), 1, 0.7, red)),
        ("circle", lambda: view.makeCosmeticCircle(V(0, 0, 0), 9, 2, 0.5, red)),
        ("arc", lambda: view.makeCosmeticCircleArc(V(3, 3, 0), 14, 20, 200, 1, 0.5, red)),
    ):
        children = item.childItems()
        for child in children:
            child.setData(mark, True)
        tags.append(make())
        left = sum(bool(child.data(mark)) for child in item.childItems())
        said = "%d of %d are left" % (left, len(children))
        h.check(
            "H a %s more is drawn alone" % what,
            left > 0.9 * len(children) or not built("2026/12/29 22:19"),
            said,
        )
        now = look()
        view.requestPaint()
        h.check("H with the %s more: as if all was drawn again" % what, now == look())
    h.check("H they are to be seen", now[0] != before)
    for tag in tags:
        view.removeCosmeticEdge(tag)  # (gone from the sheet with the next computing of the view)


def h_rects():
    """The rectangle Qt asks a line for is kept, and right again for another line or pick width."""
    import shiboken6

    settings = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    lines = [child for child in views()[0].childItems() if child.type() == EDGE]
    h.check("H the lines of the view", len(lines) > 90, len(lines))

    def right(what):
        wrong = sum(one.boundingRect() != one.shape().controlPointRect() for one in lines)
        h.check("H the rectangle of each line is right: " + what, not wrong, wrong)

    right("as drawn")
    fuzz = settings.GetFloat("EdgeFuzz", 10.0)
    small = lines[0].boundingRect().width()
    settings.SetFloat("EdgeFuzz", fuzz + 7)
    right("another width to pick")
    h.check("H it is wider then", lines[0].boundingRect().width() > small + 3)
    settings.RemFloat("EdgeFuzz")
    right("no width in the settings")
    settings.SetFloat("EdgeFuzz", fuzz)
    right("the old one")
    h.check("H it is as wide as it was", abs(lines[0].boundingRect().width() - small) < 1e-6)
    one = shiboken6.wrapInstance(shiboken6.getCppPointer(lines[0])[0], QtWidgets.QGraphicsPathItem)
    was = one.path()
    long = QtGui.QPainterPath()
    for k in range(500):
        long.cubicTo(k, k + 9, k + 5, k - 9, k + 9, k)
    one.setPath(long)
    right("another line")
    kept = _least(lambda: [one.boundingRect() for _ in range(20)])
    drawn_ = _least(lambda: [one.shape() for _ in range(20)])
    said = "%.4f of the time to draw its outline" % (kept / drawn_)
    print("[Fission 180] core_patches_view: H a rectangle takes " + said, flush=True)
    fast = kept < drawn_ / 5 or not built("2026/12/29 23:04")
    h.check("H the rectangle of a line is kept", fast, said)
    one.setPath(was)
    right("the line it was")


class Computed:
    """Counts the drawing views that are computed while it is there."""

    def __enter__(self):
        self.heard = 0
        App.addDocumentObserver(self)
        return self

    def __exit__(self, *_error):
        App.removeDocumentObserver(self)

    def slotRecomputedObject(self, obj):
        self.heard += obj.isDerivedFrom("TechDraw::DrawViewPart")


FRAMES = "User parameter:BaseApp/Preferences/Mod/TechDraw/View"


def pages():
    return [App.ActiveDocument.Page, App.ActiveDocument.Second]


def h_pages():
    """A second page, with a view of its own."""
    doc = App.ActiveDocument
    page = doc.addObject("TechDraw::DrawPage", "Second")
    page.Template = doc.addObject("TechDraw::DrawSVGTemplate", "Template2")
    page.Template.Template = doc.Template.Template
    view = doc.addObject("TechDraw::DrawViewPart", "View2")
    page.addView(view)
    view.Source, view.Direction, view.X = [doc.Plate0], V(-1, -2, 1), 100
    doc.recompute()
    page.ViewObject.doubleClicked()


h_pages.done = lambda: len(views(pages()[1])) == 1
h_pages.done_what = "the lines of the view on the second sheet"


def show_frames(mode):
    """1: the frames and points of the views are shown on the sheets, 2: they are not."""
    st.setdefault("frames", App.ParamGet(FRAMES).GetInt("ViewFrameMode", 0))
    App.ParamGet(FRAMES).SetInt("ViewFrameMode", mode)
    for view in App.ActiveDocument.findObjects("TechDraw::DrawViewPart"):
        view.requestPaint()


def shown():
    """What is on both sheets: each item, whether it is to be seen, and where."""
    result = []
    for page in pages():
        for item in sheet(page).items():
            result.append((item.type(), item.isVisible(), item.sceneBoundingRect().getRect()))
    return sorted(result)


def same_after(what, before, watcher):
    """Nothing was computed for a file, and the sheets on the screen look as they did."""
    none = not watcher.heard or not built("2026/12/29 23:47")
    h.check("H no view is computed again: " + what, none, watcher.heard)
    if not watcher.heard:  # (what is computed comes with its thread, later)
        h.check("H the sheets look as before: " + what, shown() == before)


def h_print():
    """Both sheets as files, one after the other, with frames and points on the screen and without:
    these are not in the file."""
    import TechDrawGui

    changing = rb'\(D:[^)]*\)|(xmp:\w+Date)="[^"]*"|uuid:[-0-9a-f]+|/ID \[[^\]]*\]'
    path, files = os.path.join(h.OUT_DIR, "sheet.pdf"), {}
    for mode, what in ((1, "with frames"), (2, "without frames")):
        show_frames(mode)
        before = shown()
        seen = any(visible for kind, visible, _box in before if kind == POINT)
        h.check("H points are shown " + what, seen == (mode == 1))
        with Computed() as watcher:
            for page in pages():
                TechDrawGui.exportPageAsPdf(page, path)
                with open(path, "rb") as file:
                    files[mode, page.Name] = re.sub(changing, b"", file.read())
        same_after("PDF files, " + what, before, watcher)
        with Computed() as watcher:
            TechDrawGui.exportPageAsSvg(pages()[0], path + ".svg")
        same_after("an SVG file, " + what, before, watcher)
    for page in pages():
        one, other = files[1, page.Name], files[2, page.Name]
        h.check("H a file of the sheet", one[:5] == b"%PDF-" and len(one) > 5000, len(one))
        h.check("H no frame or point is in it", one == other, (len(one), len(other)))


def h_print_fails():
    """A file that cannot be written, a sheet without a size: the frames are there after it."""
    import TechDrawGui

    show_frames(1)
    page, before = pages()[0], shown()
    with Computed() as watcher:
        try:
            TechDrawGui.exportPageAsPdf(page, os.path.join(h.OUT_DIR, "no folder", "sheet.pdf"))
        except Exception as error:
            print("[Fission 180] core_patches_view: H no file:", error, flush=True)
    same_after("a file that cannot be written", before, watcher)
    template, page.Template = page.Template, None
    try:
        TechDrawGui.exportPageAsSvg(page, os.path.join(h.OUT_DIR, "sheet.svg"))
        h.check("H a sheet without a template has no size", False)
    except Exception as error:
        print("[Fission 180] core_patches_view: H no template:", error, flush=True)
    page.Template = template
    for view in (App.ActiveDocument.View0, App.ActiveDocument.View1):
        view.requestPaint()
    back = any(item.type() == POINT and item.isVisible() for item in sheet(page).items())
    h.check("H the frames are back after a file that failed", back or not built("2026/12/29 23:47"))


def on_screen(page):
    """The sheet in front: commands work on that one."""
    page.ViewObject.show()
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    window = area.activeSubWindow()
    name = window.widget().metaObject().className() if window else ""
    h.check("H the sheet is on the screen", name == "TechDrawGui::MDIViewPage", name)


def preview():
    """What the preview of a print shows, closed again."""
    support = drawing_print_ui._support()
    pictures = []

    def seen(do=lambda sheet: sheet.pageCount() == 1):
        # (the dialog is kept in a name: without it Python lets go of what is in it)
        dialog = QtWidgets.QApplication.activeModalWidget()
        return bool(dialog) and do(dialog.findChild(support.QPrintPreviewWidget))

    def take():
        seen(lambda sheet: pictures.append(sheet.grab().toImage()))
        QtWidgets.QApplication.activeModalWidget().reject()

    h.when(seen, take, "the preview of the print")
    Gui.runCommand("Std_PrintPreview")
    return pictures


def h_preview():
    """The preview of a print has no frames, and the sheet has them again after it."""
    pictures = []
    on_screen(pages()[0])
    for mode, what in ((1, "with frames"), (2, "without frames")):
        show_frames(mode)
        before = shown()
        with Computed() as watcher:
            pictures += preview()
        same_after("the preview of a print, " + what, before, watcher)
    h.check(
        "H no frame or point is in the preview", len(pictures) == 2 and pictures[0] == pictures[1]
    )


h_preview.native_dialogs = True


def h_print_all():
    """All sheets in one file, by the command that prints them all."""
    support = drawing_print_ui._support()
    path = os.path.join(h.OUT_DIR, "all.pdf")

    def dialog():
        found = QtWidgets.QApplication.activeModalWidget()
        return found if isinstance(found, support.QPrintDialog) else None

    def write():
        found = dialog()
        found.findChild(QtWidgets.QLineEdit, "filename").setText(path)
        found.accept()

    show_frames(1)
    before = shown()
    with Computed() as watcher:
        h.when(dialog, write, "the print dialog")
        Gui.runCommand("TechDraw_PrintAll")
    with open(path, "rb") as file:
        found = re.findall(rb"/Type\s*/Page\b", file.read())
    h.check("H both sheets are in the file", len(found) == 2, len(found))
    same_after("all sheets in a file", before, watcher)


h_print_all.native_dialogs = True


def h_no_template():
    """Frames switched by hand on a sheet without a template: the program ended there."""
    page = pages()[0]
    on_screen(page)
    show_frames(3)
    if built("2026/12/29 23:47"):
        template, page.Template = page.Template, None
        points = []
        for _press in range(2):
            Gui.runCommand("TechDraw_ToggleFrame")
            items = sheet(page).items()
            points.append(any(item.type() == POINT and item.isVisible() for item in items))
        h.check("H frames without a template: on and off", points[0] != points[1], points)
        page.Template = template
    show_frames(st["frames"])


def i_save():
    """The body with the holes, as it is computed; its names must come back."""
    doc = App.ActiveDocument
    doc.Body.Placement = App.Placement(V(5, 6, 7), App.Rotation(V(1, 2, 3), 40))
    doc.recompute()
    st["shapes"] = facts(doc)
    st["path"] = os.path.join(h.OUT_DIR, "one_shape.FCStd")
    doc.saveAs(st["path"])
    App.closeDocument(doc.Name)
    st["opened"] = App.openDocument(st["path"]).Name


def facts(doc):
    """What a file must give back of each shape."""
    result = {}
    for obj in doc.Objects:
        if obj.isDerivedFrom("Part::Feature") and not obj.Shape.isNull():
            shape = obj.Shape
            exact = shape.copy(False)
            result[obj.Name] = (
                [len(kind) for kind in (shape.Faces, shape.Edges, shape.Vertexes)],
                sorted(shape.ElementMap.items()),
                [round(v, 9) for v in shape.Placement.toMatrix().A],
                shape.Orientation,
                [round(v, 7) for v in (exact.Volume, exact.Area)],
                [round(exact.getTolerance(n), 12) for n in (-1, 0, 1)],
            )
    return result


def one_shape(a, b):
    """Do two shapes have the same faces, not only equal ones?"""
    return len(a.Faces) == len(b.Faces) and all(x.isPartner(y) for x, y in zip(a.Faces, b.Faces))


def i_opened():
    doc = App.getDocument(st["opened"])
    h.check("I opening is no change", not Gui.getDocument(doc.Name).Modified and not doc.UndoCount)
    shared = one_shape(doc.Body.Shape, doc.Hole3.Shape)
    h.check("I the body and its last step are one shape", shared or not built("2026/12/29 14:50"))
    now = facts(doc)
    other = [name for name in st["shapes"] if now.get(name) != st["shapes"][name]]
    h.check("I names, places and sizes are the file's", not other and len(now) > 5, other)
    h.check("I the names are there", len(doc.Body.Shape.ElementMap) > 20)
    itself, last = shown_itself(), drawn(doc.Hole3)
    h.check(  # (the body is turned, and a turned shape's box is larger)
        "I the body draws as its last step",
        itself == last or not built("2026/12/29 14:50"),
        "%s %s" % (itself, last),
    )
    h.check("I that drawing is closed", itself[1] > 100 and itself[2] == 0, itself)
    doc.save()
    App.closeDocument(doc.Name)
    doc = App.openDocument(st["path"])
    again = facts(doc)
    h.check("I saved unchanged and opened: the same", again == now)
    App.closeDocument(doc.Name)


def s_curve(bow):
    """A plate with one side that is a curve through the same ends and the same middle for each `bow`."""
    side = Part.BSplineCurve()
    side.buildFromPolesMultsKnots(
        [V(0, 0), V(5, bow), V(10, 0), V(15, -bow), V(20, 0)], [4, 1, 4], [0, 0.5, 1], False, 3
    )
    corners = [V(20, 0), V(20, 9), V(0, 9), V(0, 0)]
    edges = [side.toShape()] + [Part.makeLine(a, b) for a, b in zip(corners, corners[1:])]
    return Part.Face(Part.Wire(edges)).extrude(V(0, 0, 3))


def patch(height):
    """A face with the same four sides and corners for each height of its inside."""
    poles = [[V(5 * i, 5 * j, 0) for j in range(4)] for i in range(4)]
    poles[1][1] = V(5, 5, height)
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(poles, [4, 4], [4, 4], [0, 1], [0, 1], False, False, 3, 3)
    return surface.toShape()


def every_kind(radius=2.0, at=8.0):
    """A shape with planes, cylinders, a cone, a ball, a ring, free curves and faces."""
    block = Part.makeBox(30, 20, 10)
    block = block.makeFillet(2, [e for e in block.Edges if e.BoundBox.ZMin > 9])
    block = block.cut(Part.makeCylinder(radius, 30, V(at, 9, -5)))
    parts = [
        block,
        Part.makeCone(4, 2, 6, V(50, 0, 0), V(0, 1, 2)),
        Part.makeSphere(5, V(70, 0, 0)),
        Part.makeTorus(8, 2, V(90, 0, 0)),
        Part.makeCylinder(3, 9, V(110, 0, 0)).cut(
            Part.makeCylinder(2, 30, V(110, -15, 4), V(0, 1, 0))
        ),
        s_curve(3),
        patch(4),
        Part.makeLoft(
            [Part.Wire(Part.makeCircle(r, V(x, 60, z))) for r, x, z in ((4, 0, 0), (6, 2, 9))]
        ),
    ]
    return Part.makeCompound(parts)


def rougher(shape, kind):
    other = shape.copy()
    other.fixTolerance(1e-5, kind)
    return other


def there_and_back(shape):
    """The same shape with other last digits, as an older program saved a body: each number was moved
    into the body's place and back."""
    place = App.Placement(V(12.3, -4.5, 6.7), App.Rotation(V(1, 2, 3), 33)).toMatrix()
    return shape.transformed(place, True).transformed(place.inverse(), True)


def pairs():
    """name -> (the last step's shape, the body's, is it the same shape?)"""
    whole = every_kind()
    box = Part.makeBox(4, 5, 6)
    return {
        "Copy": (whole, whole.copy(), True),
        "OtherDigits": (whole, there_and_back(whole), True),
        "WiderHole": (whole, every_kind(radius=2.000001), False),
        "MovedHole": (whole, every_kind(at=8.000001), False),
        "SideBetweenTheMiddles": (s_curve(3), s_curve(3.001), False),
        "InsideOfAFace": (patch(3), patch(3.001), False),
        "RoughCorners": (whole, rougher(whole, Part.Vertex), False),
        "RoughEdges": (whole, rougher(whole, Part.Edge), False),
        "RoughFaces": (whole, rougher(whole, Part.Face), False),
        "InsideOut": (box, box.copy().reversed(), False),
        "FaceLess": (Part.makeCompound(box.Faces), Part.makeCompound(box.copy().Faces[1:]), False),
        "OtherOrder": (
            Part.makeCompound(box.Faces),
            Part.makeCompound(box.copy().Faces[::-1]),
            False,
        ),
    }


def j_save():
    doc = App.newDocument("NotQuite")
    st["pairs"] = {}
    shapes = pairs()
    for number, name in enumerate(shapes):
        base = doc.addObject("Part::Feature", name + "Base")
        base.Shape = Part.makeBox(1, 2, 3)
        body = doc.addObject("PartDesign::Body", name)
        body.BaseFeature = base
        body.Placement.Base = V(0, 100 * number, 0)
    doc.addObject("PartDesign::Body", "Bare")  # (no step and no shape)
    doc.recompute()
    for name, (step, shape, same) in shapes.items():
        body = doc.getObject(name)
        st["pairs"][name] = (body.Tip.Name, same)
        doc.getObject(name + "Base").Shape = shape
        body.Tip.Shape = step
        place = body.Placement
        body.Shape = shape
        body.Placement = place
    for obj in doc.Objects:
        obj.purgeTouched()  # (nothing is computed: what was put there by hand stays)
    st["shapes"] = facts(doc)
    st["path"] = os.path.join(h.OUT_DIR, "not_quite.FCStd")
    doc.saveAs(st["path"])
    App.closeDocument(doc.Name)
    st["opened"] = App.openDocument(st["path"]).Name


def j_opened():
    doc = App.getDocument(st["opened"])
    now = facts(doc)
    for name, (step, same) in st["pairs"].items():
        body, step, base = (doc.getObject(n) for n in (name, step, name + "Base"))
        shared = (one_shape(body.Shape, step.Shape), one_shape(step.Shape, base.Shape))
        want = shared == (same, same) or (same and not built("2026/12/29 14:50"))
        kept = all(now.get(o.Name) == st["shapes"][o.Name] for o in (body, step, base))
        h.check("J %s: %s" % (name, "one shape" if same else "two shapes"), want, shared)
        h.check("J %s: each as it was saved" % name, kept)
    h.check("J a body without steps opens too", doc.Bare.Shape.isNull())
    App.closeDocument(doc.Name)


class Judged:
    """Counts how often our commands are asked whether they can be used now: those that have a button
    or menu entry of FreeCAD's (the others are never asked)."""

    asked = 0
    own = {}

    @classmethod
    def begin(cls):
        known = commands.FORGE_COMMANDS
        shown = [n for n in known if Gui.Command.get(n) and Gui.Command.get(n).getAction()]
        h.check("K commands of ours have buttons", shown, sorted(known))
        for name in shown:
            command = known[name]
            cls.own[command] = vars(command).get("IsActive")
            command.IsActive = cls.counted(command.IsActive)

    @classmethod
    def counted(cls, original):
        def is_active(command):
            cls.asked += 1
            return original(command)

        return is_active

    @classmethod
    def end(cls):
        for command, own in cls.own.items():
            del command.IsActive
            if own:
                command.IsActive = own
        cls.own.clear()


class Long:
    """A step that lets the window work on, until the time for judging the buttons has come twice."""

    fails = False

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        came = []
        timer = Gui.getMainWindow().findChild(QtCore.QTimer, "activityTimer")
        note = lambda: came.append(1)
        Gui.Command.update()  # (something changed: the buttons are to be judged soon)
        timer.timeout.connect(note)
        before = Judged.asked
        give_up = QtCore.QDeadlineTimer(20000)
        while len(came) < 2 and Judged.asked == before and not give_up.hasExpired():
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        timer.timeout.disconnect(note)
        st["came"], st["during"], st["asked"] = len(came), Judged.asked - before, Judged.asked
        if Long.fails:
            raise ValueError("this step fails (on purpose)")


def k_counts():
    Judged.begin()
    doc = App.newDocument("Long")
    Long(doc.addObject("App::FeaturePython", "Step"))
    Gui.Command.update()
    h.wait_for(lambda: Judged.asked > 0, "K the buttons are judged")


def k_long():
    App.ActiveDocument.recompute()
    check_long("K a recompute")


def check_long(what):
    patched = built("2026/12/29 17:30")
    h.check(what + ": the time came", st["came"] >= (2 if patched else 1), st["came"])
    none = st["during"] == 0
    h.check(what + ": no button judged in the middle", none or not patched, st["during"])
    h.wait_for(lambda: Judged.asked > st["asked"], what + " is over: the buttons are judged")


def k_fails():
    doc = App.ActiveDocument
    Long.fails = True
    doc.Step.touch()
    doc.recompute()
    h.check("K the step failed", not doc.Step.isValid())
    check_long("K a recompute that fails")
    h.new_errors()  # (its message)
    Judged.end()
    App.closeDocument(doc.Name)


def of_type(name):
    from pivy import coin

    return coin.SoType.fromName(coin.SbName(name)).createInstance()


def crowd(root, shown=True):
    """Many nodes below root that do nothing with events, and are drawn or not."""
    from pivy import coin

    for _number in range(400):
        branch = coin.SoSeparator()
        choice = coin.SoSwitch()
        choice.whichChild = coin.SO_SWITCH_ALL if shown else coin.SO_SWITCH_NONE
        for node in (coin.SoMaterial(), coin.SoTransform(), coin.SoDrawStyle(), coin.SoCube()):
            choice.addChild(node)
        branch.addChild(choice)
        root.addChild(branch)
    return root


def l_listeners():
    from pivy import coin

    action = coin.SoHandleEventAction(coin.SbViewportRegion(100, 100))
    event = coin.SoLocation2Event()
    heard = []

    def send(root, times=1):
        for _time in range(times):
            action.setEvent(event)
            action.apply(root)

    def listener():
        ears = coin.SoEventCallback()
        ears.addEventCallback(
            coin.SoLocation2Event.getClassTypeId(), lambda *_args: heard.append(1)
        )
        return ears

    def expect(what, count):
        del heard[:]
        send(top)
        h.check("L " + what, len(heard) == count, len(heard))

    top, plain = coin.SoSeparator(), crowd(coin.SoSeparator())
    root, inner = of_type("SoFCSelectionRoot"), of_type("SoFCSelectionRoot")
    top.addChild(crowd(root))
    root.addChild(inner)
    ratio = _least(lambda: send(top, 20)) / _least(lambda: send(plain, 20))
    limit = 0.2 if built("2026/12/29 18:25") else 1e9
    h.check("L what nobody listens to is passed quickly", ratio < limit, "%.3f" % ratio)

    expect("nobody listens", 0)
    ears = listener()
    root.getChild(7).addChild(ears)
    expect("somebody listens now", 1)
    expect("and still does", 1)
    root.getChild(7).removeChild(ears)
    expect("no longer", 0)
    deep = coin.SoSwitch()
    inner.addChild(deep)
    expect("a hidden part is added", 0)
    deep.addChild(listener())
    expect("a listener in the hidden part", 0)
    deep.whichChild = 0
    expect("it is shown", 1)
    root.getChild(3).addChild(listener())
    expect("two listen", 2)
    deep.whichChild = coin.SO_SWITCH_NONE
    expect("one of them is hidden", 1)

    twice, part = coin.SoSwitch(), coin.SoSeparator()
    for node in (part, coin.SoSeparator(), part):
        twice.addChild(node)
    twice.whichChild = 2
    inner.addChild(twice)
    expect("a part that is in a switch twice", 1)
    part.addChild(listener())
    expect("somebody listens in it", 2)

    ring = of_type("SoFCSelectionRoot")
    ring.addChild(top)
    inner.addChild(ring)
    send(top)
    h.check("L a scene that contains itself is no endless walk", True)
    inner.removeChild(ring)


def m_ring():
    doc = App.newDocument("Picked")
    ring = doc.addObject("Part::Feature", "Ring")
    ring.Shape = Part.makeTorus(20, 5).fuse(Part.makeBox(4, 4, 9, V(16, 0, 0)))
    ring.ViewObject.Deviation = 0.02
    doc.recompute()


def m_pick():
    from pivy import coin

    doc = App.ActiveDocument
    ring = doc.Ring

    def found(name):
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName(coin.SbName(name)))
        search.setSearchingAll(True)
        search.apply(ring.ViewObject.RootNode)
        return search.getPath().getTail()

    points = found("Coordinate3")
    action = coin.SoRayPickAction(coin.SbViewportRegion(400, 400))
    action.setPickAll(True)
    action.setRadius(5)

    def alone(shape):
        root = coin.SoSeparator()
        root.addChild(points)
        root.addChild(shape)
        return root

    def pick(root, start, way):
        action.setRay(coin.SbVec3f(*start), coin.SbVec3f(*way))
        action.apply(root)
        hits = action.getPickedPointList()
        return [tuple(hits[i].getPoint().getValue()) for i in range(hits.getLength())]

    edges = [p for edge in ring.Shape.Edges for p in edge.discretize(15)]
    rays = [((p.x + 0.01, p.y, 40), (0, 0, -1)) for p in edges]
    rays += [
        ((x, y, 40), (0.05 * (x % 3), 0.1, -1))
        for x in range(-27, 28, 3)
        for y in range(-27, 28, 3)
    ]
    for name, other in (
        ("SoBrepFaceSet", coin.SoIndexedFaceSet()),
        ("SoBrepEdgeSet", coin.SoIndexedLineSet()),
    ):
        ours = found(name)
        index = list(ours.coordIndex.getValues())
        other.coordIndex.setValues(0, len(index), index)
        a, b = alone(ours), alone(other)
        met = [(pick(a, *ray), pick(b, *ray)) for ray in rays]
        same = sum(1 for one, two in met if one == two)
        hits = sum(len(two) for _one, two in met)
        h.check(
            "M %s: the same places" % name, same == len(rays) and hits > 5, (same, len(rays), hits)
        )
        through = ((0, 0, 40), (0, 0, -1))  # (through the hole: near everything, meets nothing)
        h.check("M %s: nothing is met in the hole" % name, not pick(a, *through))
        ratio = _least(lambda: pick(a, *through)) / _least(lambda: pick(b, *through))
        limit = LIMIT_56 if built("2026/12/29 18:25") else 1e9
        h.check("M %s: a miss is quick" % name, ratio < limit, "%.2f of Coin's time" % ratio)

    # a big shape far from the ray: the box that Coin keeps around it is asked first, not its lines
    count = 60000
    points = coin.SoCoordinate3()
    points.point.setValues(0, count, [(i % 100, i % 77, i % 13) for i in range(count)])
    index = list(range(count)) + [-1]
    roots = []
    for shape in (of_type("SoBrepEdgeSet"), coin.SoIndexedLineSet()):
        shape.coordIndex.setValues(0, len(index), index)
        roots.append(alone(shape))
        roots[-1].boundingBoxCaching = coin.SoSeparator.OFF  # (as FreeCAD has it for objects)
        for _time in range(3):  # (it keeps the box when measuring it took long)
            coin.SoGetBoundingBoxAction(coin.SbViewportRegion(400, 400)).apply(roots[-1])
    beside = ((500, 500, 40), (0, 0, -1))
    ratio = _least(lambda: pick(roots[0], *beside)) / _least(lambda: pick(roots[1], *beside))
    passed = ratio < 5 or not built("2026/12/29 19:00")
    h.check("M a big shape beside the ray is passed by its box", passed, "%.1f times" % ratio)
    App.closeDocument(doc.Name)


class Picture:
    """Draws `root` in a picture of its own, outside the view, and says whether anything is in it."""

    def __init__(self, root):
        from pivy import coin

        self.top = coin.SoSeparator()
        self.top.renderCaching = coin.SoSeparator.OFF  # (each picture is drawn from the nodes)
        self.camera = coin.SoOrthographicCamera()
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        for node in (self.camera, light, root):
            self.top.addChild(node)
        self.renderer = None
        self.camera.viewAll(self.top, coin.SbViewportRegion(60, 60))

    def draw(self):
        """The colours of its points, None when nothing could be drawn."""
        path = os.path.join(h.OUT_DIR, "core_patches_view-picture.png")
        # (a new one each time: the second picture of a renderer has leftovers of the memory in it)
        self.renderer = Gui.SoQtOffscreenRenderer(60, 60)
        self.renderer.setBackgroundColor(0.0, 0.0, 0.0)
        if not self.renderer.render(self.top):
            return None
        self.renderer.writeToImage(path)
        image = QtGui.QImage(path)
        os.remove(path)
        size = range(min(image.width(), image.height()))
        return [image.pixel(x, y) & 0xFFFFFF for x in size for y in size] or None

    def expect(self, what, something):
        drawn = self.draw()
        full = 0 if drawn is None else sum(1 for colour in drawn if colour)
        h.check("N " + what, drawn is not None and (full > 0) == something, full)
        return drawn


def n_nothing():
    from pivy import coin

    root, inner = of_type("SoFCSelectionRoot"), of_type("SoFCSelectionRoot")
    crowd(root, shown=False)
    root.addChild(inner)
    picture = Picture(root)
    picture.camera.height = 4

    def shows(what, something=True):
        return picture.expect(what, something)

    shows("all is hidden", False)
    part = root.getChild(5).getChild(0)
    part.whichChild = coin.SO_SWITCH_ALL
    shows("one part is shown")
    part.whichChild = coin.SO_SWITCH_NONE
    shows("and hidden", False)
    part.whichChild = 3
    shows("only its shape is shown")
    part.whichChild = 0
    shows("only its material", False)

    deep = coin.SoSwitch()
    inner.addChild(deep)
    shows("an empty switch is added", False)
    deep.addChild(coin.SoCube())
    shows("a shape in it, hidden", False)
    deep.whichChild = 0
    shows("the switch is turned on")
    deep.removeChild(0)
    shows("the shape is taken out", False)
    deep.addChild(coin.SoCube())
    shows("and put back")
    leader = coin.SoSwitch()
    deep.whichChild.connectFrom(leader.whichChild)
    shows("the switch follows another one that is off", False)
    leader.whichChild = 0
    shows("which is turned on")
    leader.whichChild = coin.SO_SWITCH_NONE
    shows("and off", False)

    twice, holder = coin.SoSwitch(), coin.SoSeparator()
    for node in (holder, coin.SoSeparator(), holder):
        twice.addChild(node)
    twice.whichChild = 2
    inner.addChild(twice)
    shows("an empty part that is in a switch twice", False)
    holder.addChild(coin.SoCube())
    shows("a shape in it")
    inner.removeChild(twice)
    shows("it is taken out", False)

    called = []
    own = coin.SoCallback()
    own.setCallback(lambda *_args: called.append(1), None)
    inner.addChild(own)
    shows("a node that does something of its own", False)
    h.check(
        "N it is called for each picture", called and picture.draw() and len(called) > 1, called
    )


def n_passed():
    """What an object that shows nothing costs in a picture, against an empty one."""
    from pivy import coin

    branch, many, all_of_them = coin.SoSeparator(), coin.SoGroup(), coin.SoGroup()
    hidden = coin.SoSwitch()  # (it shows none)
    hidden.addChild(coin.SoCube())
    for node in (coin.SoMaterial(), coin.SoTransform(), hidden):
        branch.addChild(node)
    for _time in range(400):
        many.addChild(branch)
    for _time in range(400):
        all_of_them.addChild(many)
    root = of_type("SoFCSelectionRoot")
    root.addChild(all_of_them)
    full, empty = Picture(root), Picture(of_type("SoFCSelectionRoot"))
    empty.expect("an object without anything in it", False)
    full.expect("160,000 hidden parts", False)
    ratio = _least(lambda: full.renderer.render(full.top)) / _least(
        lambda: empty.renderer.render(empty.top)
    )
    limit = LIMIT_57 if built("2026/12/29 19:00") else 1e9
    h.check("N they cost nothing in the next picture", ratio < limit, "%.1f times" % ratio)


def n_object():
    doc = App.newDocument("Shown")
    block = doc.addObject("Part::Box", "Block")
    doc.recompute()
    vp = block.ViewObject
    picture = Picture(vp.RootNode)
    first = picture.expect("an object", True)
    vp.Visibility = False
    picture.expect("the object is hidden", False)
    block.Length = 4
    doc.recompute()
    picture.expect("changed while hidden", False)
    vp.Visibility = True
    h.check("N shown again: as it is now", picture.expect("shown again", True) != first)
    vp.Visibility = False
    block.Length = 10
    doc.recompute()
    vp.Visibility = True
    h.check("N as at first: the same picture", picture.expect("and once more", True) == first)
    vp.Visibility = False
    Gui.Selection.addSelection(block)
    picture.expect("selected while hidden", False)
    vp.Visibility = True
    h.check("N shown: drawn as selected", picture.expect("a selected object", True) != first)
    Gui.Selection.clearSelection()
    h.check("N no longer selected", picture.expect("the selection is cleared", True) == first)
    App.closeDocument(doc.Name)


class Watcher:
    def __init__(self, wanted=None):
        self.heard = []
        if wanted is not None:
            self.slotChangedObjectProperties = wanted

    def slotChangedObject(self, vp, prop):
        self.heard.append((vp.Object.Name, prop))


def o_watchers():
    doc = App.newDocument("Watched")
    vp = doc.addObject("Part::Box", "Block").ViewObject
    some, every, wrong = Watcher(["Visibility"]), Watcher(), Watcher(7)
    for one in (some, every, wrong):
        Gui.addDocumentObserver(one)
    try:
        vp.Transparency = 30
        vp.Visibility = False
    finally:
        for one in (some, every, wrong):
            Gui.removeDocumentObserver(one)
    both = {("Block", "Transparency"), ("Block", "Visibility")}
    h.check("O one without names hears of all", both <= set(every.heard), every.heard)
    h.check("O one with a wrong list too", wrong.heard == every.heard, wrong.heard)
    named = set(some.heard) == {("Block", "Visibility")} or not built("2026/12/29 19:00")
    h.check("O one with names hears of these only", named, some.heard)
    App.closeDocument(doc.Name)


RED = b"\xff\0\0\xff"


class Chip:
    """What is on the graphics chip: asked while a view draws, at a node behind all others, because
    only then is it that view's turn there."""

    TEXTURE, BOUND, WIDTH, HEIGHT, RGBA, BYTE = 0x0DE1, 0x8069, 0x1000, 0x1001, 0x1908, 0x1401

    def __init__(self, view, scene):
        from pivy import coin

        self.gl = ctypes.CDLL("libGL.so.1")
        self.view, self.todo, self.answer = view, None, None
        self.last = coin.SoCallback()
        self.last.setCallback(self._drawn, None)
        for node in (scene, self.last):
            view.getSceneGraph().addChild(node)

    def _drawn(self, *_args):
        if self.todo:
            todo, self.todo = self.todo, None
            bound = ctypes.c_int()
            self.gl.glGetIntegerv(self.BOUND, ctypes.byref(bound))
            try:
                self.answer = (bound.value, todo())
            finally:
                self.gl.glBindTexture(self.TEXTURE, bound.value)

    def ask(self, todo):
        """Draws the view, twice: the answer is from the end of the second picture."""
        for what in (int, todo):
            self.todo, self.answer = what, None
            self.last.touch()
            self.view.redraw()
            h.wait_for(lambda: self.answer is not None, "the view to be drawn")
        self.bound, answer = self.answer
        return answer

    def _size(self, name):
        self.gl.glBindTexture(self.TEXTURE, name)
        size = [ctypes.c_int(), ctypes.c_int()]
        for value, what in zip(size, (self.WIDTH, self.HEIGHT)):
            self.gl.glGetTexLevelParameteriv(self.TEXTURE, 0, what, ctypes.byref(value))
        return size[0].value, size[1].value

    def pictures(self):
        """{name of the texture: (its size, its colours)}"""
        found = {}
        for name in range(1, 4000):
            if self.gl.glIsTexture(name):
                size = self._size(name)
                if 0 < size[0] * size[1] < 90000:
                    room = ctypes.create_string_buffer(size[0] * size[1] * 4)
                    self.gl.glGetTexImage(self.TEXTURE, 0, self.RGBA, self.BYTE, room)
                    found[name] = (size, room.raw)
        self.last_seen = found
        return found

    def mark(self, names):
        """Writes one red point into each of them: it is gone when the picture is sent again."""
        for name in names:
            self.gl.glBindTexture(self.TEXTURE, name)
            point = (0, 0, 0, 1, 1, self.RGBA, self.BYTE, RED)
            self.gl.glTexSubImage2D(self.TEXTURE, *point)


def a_label(text):
    label = of_type("SoDatumLabel")
    label.getField("string").setValue(text)
    label.getField("pnts").setValues(0, 2, [(0, 0, 0), (20, 0, 0)])
    return label


def windows():
    return Gui.getMainWindow().findChild(QtWidgets.QMdiArea)


def p_labels():
    from pivy import coin

    if not built("2026/12/29 21:00"):
        return
    App.newDocument("Labels")
    view = Gui.ActiveDocument.ActiveView
    view.viewTop()
    scene = coin.SoSeparator()
    scene.renderCaching = coin.SoSeparator.OFF  # (as in an open sketch: in a list nothing is kept)
    place = coin.SoTranslation()
    place.translation = (0, 30, 0)
    scene.addChild(place)
    chip = Chip(view, scene)

    def added(text):
        """(the label, the textures that came with it) of a label more."""
        before = chip.ask(chip.pictures)
        label, step = a_label(text), coin.SoTranslation()
        step.translation = (0, -9, 0)
        scene.addChild(step)
        scene.addChild(label)
        view.fitAll()  # (what is out of the picture is not drawn, and has no texture then)
        return label, [name for name in chip.ask(chip.pictures) if name not in before]

    made = [added(text) for text in ("12.50", "7", "31.2 mm")]
    h.check("P each label's picture is kept once", [len(m[1]) for m in made] == [1, 1, 1], made)
    h.check("P none of them stays bound", chip.bound == 0, chip.bound)
    labels, first = [m[0] for m in made], [name for m in made for name in m[1]]
    chip.ask(lambda: chip.mark(first))

    def marked():
        there = chip.ask(chip.pictures)
        return [name in there and there[name][1][:4] == RED for name in first]

    h.check("P drawn again: not sent again", marked() == [True] * 3, first)
    view.zoomIn()
    h.check("P nor when it is seen from nearer", marked() == [True] * 3, first)
    view.fitAll()
    labels[0].getField("string").setValue("13.75")
    h.check("P a changed text: only that one", marked() == [False, True, True], first)
    like, name = added("13.75")
    there = chip.ask(chip.pictures)
    same = len(name) == 1 and len(first) == 3 and there[name[0]] == there[first[0]]
    h.check("P it is the picture of the new text", same, (name, first))
    labels[1].getField("textColor").setValue(coin.SbColor(1, 0, 0))
    h.check("P a changed colour: only that one", marked() == [False, False, True], first)
    scene.removeChild(like)
    del like
    h.check(
        "P a label that is gone leaves none", not set(name) & set(chip.ask(chip.pictures)), name
    )
    st["labels"] = (chip, scene, labels, first, windows().activeSubWindow())
    Gui.runCommand("Std_ViewCreate")


def p_two_views():
    if "labels" not in st:
        return
    chip, scene, labels, first, window = st.pop("labels")
    other = Chip(Gui.ActiveDocument.ActiveView, scene)
    other.view.viewTop()
    other.view.fitAll()
    first_view = [chip.last_seen.get(name) for name in first[:1]]
    names = [n for n, what in other.ask(other.pictures).items() if what in first_view]
    # (the views of one window share what is on the chip: the same texture, else one of its own)
    h.check("P a second view has it too, once", len(names) == 1, (names, first))
    scene.removeChild(labels.pop(0))
    there = other.ask(other.pictures)
    windows().setActiveSubWindow(window)  # (a view that is behind another one does not draw)
    there.update(chip.ask(chip.pictures))
    h.check("P a label gone from both leaves none", not set(names) & set(there), names)
    for one in (chip, other):
        one.view.getSceneGraph().removeChild(one.last)
        one.view.getSceneGraph().removeChild(scene)
    App.closeDocument("Labels")


FORM = """<ui version="4.0"><class>Words</class><widget class="QDialog" name="Words">
<widget class="QLabel" name="words"/></widget></ui>"""


class One:
    ran = []

    def GetResources(self):
        return {"MenuText": "One"}

    def Activated(self, *_number):
        self.ran.append(1)


class Both:
    """A group with the same tool twice."""

    def GetResources(self):
        return {"MenuText": "Both"}

    def GetCommands(self):
        return ("Fission180Test_One", "Fission180Test_One")


def q_groups():
    """#74: a group command run by the number of a tool, before it stood in any menu."""
    st["wrong"] = patched()  # (else each of these ends the program)
    if not st["wrong"]:
        return
    Gui.addCommand("Fission180Test_One", One())
    Gui.addCommand("Fission180Test_Both", Both())
    for number in (1, 0, 2, 99, -1):
        Gui.runCommand("Fission180Test_Both", number)
    h.check("Q a group of a script runs the tools it has", len(One.ran) == 2, One.ran)
    App.newDocument("Slips")
    for number in (2, 99, -1, 0):
        Gui.Command.get("Std_DrawStyle").run(number)


def q_sketch():
    """An action that stands in two groups belongs to the last one: the other has more tools than actions."""
    if not st["wrong"]:
        return
    said = re.findall(r"The command (\w+) has no tool number (-?\d+)", h.report_text())  # (written after the step)
    group, style = "Fission180Test_Both", "Std_DrawStyle"
    right = said == [(group, "2"), (group, "99"), (group, "-1"), (style, "99"), (style, "-1")]
    h.check("Q a number that is not there is refused, and the report says so", right, said)

    before = Gui.activeWorkbench().name()
    Gui.activateWorkbench("SketcherWorkbench")
    doc = App.ActiveDocument
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 0)))
    doc.recompute()
    Gui.activeDocument().setEdit(sketch.Name)
    st["sketch"] = (sketch, before)


def q_constraints():
    if not st["wrong"]:
        return
    sketch, before = st.pop("sketch")
    kinds = []
    for group, number in (("Sketcher_CompHorVer", 1), ("Sketcher_CompConstrainTools", 7)):
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection("Slips", sketch.Name, "Edge1")
        Gui.runCommand(group, number)
        kinds += [constraint.Type for constraint in sketch.Constraints]
        while sketch.ConstraintCount:
            sketch.delConstraint(0)
    Gui.activeDocument().resetEdit()
    Gui.activateWorkbench(before)
    h.check("Q the last tool of a sketch's group runs", kinds == ["Horizontal", "Block"], kinds)


class Everything:
    def allow(self, *_picked):
        return True


def q_gates():
    """#73: what may be picked, given as a text, a filter or a script's own."""
    if not st["wrong"]:
        return
    doc = App.ActiveDocument
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    edges = "SELECT Part::Feature SUBELEMENT Edge"

    def picked(*gate):
        Gui.Selection.addSelectionGate(*gate)
        Gui.Selection.clearSelection()
        for name in ("Edge1", "Face1"):
            Gui.Selection.addSelection("Slips", "Box", name)
        got = [name for one in Gui.Selection.getSelectionEx() for name in one.SubElementNames]
        Gui.Selection.removeSelectionGate()
        Gui.Selection.clearSelection()
        return got

    got = [picked(edges), picked(Gui.Selection.Filter(edges)), picked(Gui.Selection.Filter(edges), 1)]
    h.check("Q only edges, by a text and by a filter", got == [["Edge1"]] * 3, got)
    got = picked(Everything(), 0)
    h.check("Q both, by a script's own", got == ["Edge1", "Face1"], got)


def q_not_drawn():
    """#74 and #75: an object without a scene, a view without its preview, half an emoji."""
    if not st["wrong"]:
        return
    doc = App.ActiveDocument
    sent = doc.addObject("Mesh::Export", "Sent").ViewObject
    if sent is not None:
        sent.SelectionStyle = "BoundBox"
        h.check("Q an object that is not drawn has no scene", sent.RootNode is None, sent.RootNode)
        h.check("Q nor one to copy", Gui.subgraphFromObject(sent.Object) is None)
    step = doc.addObject("PartDesign::FeaturePython", "Step").ViewObject
    step.PreviewColor = (1.0, 0.0, 0.0)
    h.check("Q a preview's colour before there is one", step.PreviewColor[:3] == (1.0, 0.0, 0.0), step.PreviewColor)
    path = os.path.join(h.OUT_DIR, "words.ui")
    with open(path, "w", encoding="utf-8") as file:
        file.write(FORM)
    form, said = Gui.createDialog(path), []
    for text in (chr(0xD83D), ["a", chr(0xD83D)], "right"):
        try:
            form.setValue("words", "text", text)
        except Exception as error:
            said.append(type(error).__name__)
    got = (said, form.value("words", "text"))
    h.check("Q half an emoji for a form's text", got == (["UnicodeEncodeError"] * 2, "right"), got)
    App.closeDocument("Slips")


h.run(
    "core_patches_view",
    [
        a_body,
        a_look,
        b_kept,
        b_copy,
        b_twice,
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
        h_line,
        h_rects,
        h_pages,
        h_print,
        h_print_fails,
        h_preview,
        h_print_all,
        h_no_template,
        i_save,
        i_opened,
        j_save,
        j_opened,
        k_counts,
        k_long,
        k_fails,
        l_listeners,
        m_ring,
        m_pick,
        n_nothing,
        n_object,
        n_passed,
        o_watchers,
        p_labels,
        p_two_views,
        q_groups,
        q_sketch,
        q_constraints,
        q_gates,
        q_not_drawn,
    ],
    paced_by="state",
)
