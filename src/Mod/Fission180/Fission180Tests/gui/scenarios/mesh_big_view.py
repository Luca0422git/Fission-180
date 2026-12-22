# SPDX-License-Identifier: LGPL-2.1-or-later
"""A mesh body of many triangles in the 3D view (mesh_fast): the same picture as FreeCAD's own
drawing, for a bounded amount of work. The bounds are counts, not seconds. A rough ball of
80,000 triangles.

A  Shown: drawn by the fast nodes, built once.
B  The same pictures as with FreeCAD's own nodes (mesh_fast off, then on again, the same
   camera): plain, selected, recoloured, Wireframe, Flat Lines, Points, a section through it,
   a colour for each face, that one with lines; see-through nearly the same (its pieces are
   sorted, not its triangles).
C  The pointer over the middle: a pick looks at under a tenth of the triangles and finds the
   body; a click selects it. A window round the body takes it, a window over half of it does
   not, a crossing over a corner of it does; nothing does while the Display menu hides mesh bodies.
D  Close up: the pieces off the screen are not drawn.
E  Recolour, select, hide, show: nothing is built again. The mesh changed: once. Hidden and
   changed: not until it is shown. Undo of a deleted body: fast again.
F  The browser's warning comes from the background check: closed: none; with a triangle taken
   out: "1 hole", and the import report counts its three open edges.
G  Hidden, its browser row hovered: the ghost is made of the same buffers, in its place.
H  Saved, closed, opened: ready when the file is read, before the view is drawn once.
I  mesh_fast off: FreeCAD's nodes are back in their places, none of ours left.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
import numpy as np
from PySide import QtGui

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i
from Fission180Tests.gui import selection_input as p

V = App.Vector
R = 20.0
state = {}


def fast():
    from fission180 import mesh_fast

    return mesh_fast


def rough_ball(rows=200, columns=200):
    """A closed ball of 2 * rows * columns triangles, moved in and out by up to 0.05 mm."""
    import Mesh

    points = [(0.0, 0.0, R)]
    for r in range(1, rows + 1):
        up = math.pi * r / (rows + 1)
        for c in range(columns):
            k = len(points)
            q = R + 0.05 * math.sin(12.9898 * k) * math.cos(78.233 * k)
            turn = 2 * math.pi * c / columns
            points.append((q * math.sin(up) * math.cos(turn), q * math.sin(up) * math.sin(turn),
                           q * math.cos(up)))
    points.append((0.0, 0.0, -R))
    faces = []
    at = lambda r, c: 1 + r * columns + c % columns
    for c in range(columns):
        faces.append((0, at(0, c), at(0, c + 1)))
        faces.append((len(points) - 1, at(rows - 1, c + 1), at(rows - 1, c)))
        for r in range(rows - 1):
            faces.append((at(r, c), at(r + 1, c), at(r + 1, c + 1)))
            faces.append((at(r, c), at(r + 1, c + 1), at(r, c + 1)))
    return Mesh.Mesh(([V(*p) for p in points], faces))


def body():
    return App.ActiveDocument.getObject("Ball")


def drawing(obj=None):
    return fast().drawing_of(obj or body())


def drawn_fast(obj=None):
    d = drawing(obj)
    return d is not None and d.switch.whichChild.getValue() == 1


def built():
    return fast().COUNTS["built"]


def picture():
    """What the 3D view shows. (Qt's own paint event lets Coin's sensors run first; grab()
    alone does not.)"""
    from pivy import coin

    h.view_drawn("the mesh to be drawn")
    coin.SoDB.getSensorManager().processDelayQueue(False)
    image = h.gl_widget().grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    bits = np.frombuffer(bytes(image.constBits())[: image.sizeInBytes()], np.uint8)
    return bits.reshape(image.height(), image.bytesPerLine())[:, : 4 * image.width()].astype(int)


def compare(label, share=0.0005):
    """The same view drawn by the fast nodes and by FreeCAD's."""
    ours = picture()
    if not h.check("%s: drawn fast" % label, drawn_fast(), fast().COUNTS):
        return
    fast().disable()
    if not h.check("%s: then by FreeCAD" % label, drawing() is None):
        return
    theirs = picture()
    fast().enable()
    apart = np.abs(ours - theirs).reshape(ours.shape[0], -1, 4)[:, :, :3].max(axis=2)
    far = float((apart > 8).mean())
    if far > share:
        for name, shot in (("fast", ours), ("freecad", theirs)):
            keep = shot.astype(np.uint8).tobytes()
            QtGui.QImage(keep, shot.shape[1] // 4, shot.shape[0], shot.shape[1],
                         QtGui.QImage.Format_RGB32).save("%s/%s-%s.png" % (h.OUT_DIR, label, name))
    h.check("%s: the same picture" % label, far <= share,
            "%.4f %% of the pixels differ, at most by %d" % (100 * far, apart.max()))


# -- A ----------------------------------------------------------------------------------------
def a_make():
    state["built"] = built()
    ball = App.ActiveDocument.addObject("Mesh::Feature", "Ball")
    ball.Mesh = rough_ball()
    App.ActiveDocument.recompute()


def a_check():
    h.check("80,000 triangles", body().Mesh.CountFacets == 80000, body().Mesh.CountFacets)
    h.fit()
    h.check("drawn fast", drawn_fast(), fast().COUNTS)
    h.check("built once", built() == state["built"] + 1, fast().COUNTS)
    middle = picture()[h.gl_widget().height() // 2]
    h.check("there is something to see", len(np.unique(middle)) > 20, len(np.unique(middle)))


# -- B ----------------------------------------------------------------------------------------
def b_plain():
    compare("plain")
    Gui.Selection.addSelection(body())
    compare("selected")
    Gui.Selection.clearSelection()
    body().ViewObject.ShapeColor = (0.8, 0.2, 0.2)
    compare("recoloured")


def b_modes():
    # (a point several triangles share is drawn once for each: which one is last on it differs)
    for mode, share in (("Wireframe", 0.0005), ("Flat Lines", 0.0005), ("Points", 0.05)):
        body().ViewObject.DisplayMode = mode
        compare(mode, share)
    body().ViewObject.DisplayMode = "Shaded"


def b_section():
    Gui.ActiveDocument.ActiveView.toggleClippingPlane(1, pla=App.Placement(V(0, 0, 3), App.Rotation()))
    compare("section")
    Gui.ActiveDocument.ActiveView.toggleClippingPlane(0)


def b_groups():
    ball = body()
    ball.addProperty("App::PropertyColorList", "FaceColors")
    middles = np.array([[sum(p[k] for p in f.Points) for k in range(3)] for f in ball.Mesh.Facets])
    group = (middles[:, 2] > 0) * 1 + (middles[:, 0] > 0) * 2
    colours = [(0.9, 0.2, 0.2), (0.2, 0.8, 0.2), (0.2, 0.3, 0.9), (0.9, 0.8, 0.1)]
    ball.FaceColors = [colours[g] for g in group]
    ball.ViewObject.Coloring = True
    was = built()
    compare("face groups")
    h.check("the colours are ours", any(p.whichChild.getValue() == -3 for p in drawing().places))
    ball.ViewObject.DisplayMode = "Flat Lines"
    compare("face groups with lines")
    ball.ViewObject.DisplayMode = "Shaded"
    Gui.Selection.addSelection(ball)
    compare("face groups selected")
    Gui.Selection.clearSelection()
    ball.ViewObject.Transparency = 60
    compare("face groups see-through", 0.02)
    ball.ViewObject.Transparency = 0
    ball.FaceColors = [colours[3 - g] for g in group]
    ball.ViewObject.Coloring = True
    compare("other group colours")
    ball.ViewObject.Coloring = False
    compare("groups off")
    h.check("built for the comparisons only", built() - was == 6, built() - was)


def b_clear():
    body().ViewObject.Transparency = 60
    compare("see-through", 0.02)
    body().ViewObject.Transparency = 0


# -- C ----------------------------------------------------------------------------------------
def count_pieces():
    """A counter in every piece: how many a pick looks into, how many a frame draws."""
    from pivy import coin

    seen = state["seen"] = {"pick": 0, "draw": 0}

    def hear(_data, action):
        if action.isOfType(coin.SoRayPickAction.getClassTypeId()):
            seen["pick"] += 1
        elif action.isOfType(coin.SoGLRenderAction.getClassTypeId()):
            seen["draw"] += 1

    top = drawing().fast
    total = 0
    state["nodes"] = []
    for g in range(top.getNumChildren()):
        group = top.getChild(g)
        if not group.isOfType(coin.SoSeparator.getClassTypeId()):
            continue
        for k in range(group.getNumChildren()):
            node = coin.SoCallback()
            node.setCallback(hear, None)
            group.getChild(k).insertChild(node, 0)
            state["nodes"].append(node)
            total += 1
    state["pieces"] = total


def c_pick():
    count_pieces()
    picture()  # (the boxes are worked out with the first frame)
    state["seen"]["pick"] = 0
    pos = h.screen_point(V(0, 0, 0))
    info = Gui.ActiveDocument.ActiveView.getObjectInfo(
        (int(pos.x()), int(h.gl_widget().height() - pos.y())))
    h.check("the pick finds the body", bool(info) and info["Object"] == "Ball", info)
    looked = state["seen"]["pick"]
    h.check("it looks into few pieces", 0 < looked <= state["pieces"] / 5,
            "%d of %d" % (looked, state["pieces"]))
    back = Gui.ActiveDocument.ActiveView.getViewDirection() * -1.0
    at = V(info["x"], info["y"], info["z"])
    h.check("on the near side", at.dot(back) > 0.95 * R, at.dot(back))


def c_click():
    h.click(V(0, 0, 0))


def c_check():
    chosen = [x.ObjectName for x in Gui.Selection.getSelectionEx()]
    h.check("a click selects it", chosen == ["Ball"], chosen)
    Gui.Selection.clearSelection()


def corners(size):
    return [V(x, y, z) for x in (-size, size) for y in (-size, size) for z in (-size, size)]


def c_box(points, crossing, most=None):
    """A selection box round 3D points; it may look at `most` of the body's points."""

    def step():
        from fission180 import mesh_fast_core as core

        looked, was = [], core.on_screen
        core.on_screen = lambda spots, *rest: looked.append(len(spots)) or was(spots, *rest)
        Gui.Selection.clearSelection()
        try:
            p.box_around(points, margin=4, crossing=crossing)
        finally:
            core.on_screen = was
        if most is not None:
            h.check("a box round a big body looks at few points", 0 < sum(looked) <= most, looked)

    step.__name__ = "c_box_%s" % ("crossing" if crossing else "window")
    return step


def c_boxed(label, taken):
    def step():
        chosen = [x.ObjectName for x in Gui.Selection.getSelectionEx()]
        h.check("%s: %s" % (label, "it is taken" if taken else "it is not"),
                chosen == (["Ball"] if taken else []), chosen)
        Gui.Selection.clearSelection()

    step.__name__ = "c_boxed"
    return step


def c_all_off():
    from fission180 import display_ui

    doc = App.ActiveDocument
    step = doc.addObject("Mesh::FeaturePython", "Step")
    h.check("a mesh step's body is one of the mesh bodies the Display menu hides",
            display_ui.kind_of(step) == display_ui.kind_of(doc.Ball) == "Mesh Bodies",
            display_ui.kind_of(step))
    doc.removeObject(step.Name)
    Gui.runCommand("Fission180_ShowMeshBodies")


def c_all_on():
    Gui.runCommand("Fission180_ShowMeshBodies")


# -- D ----------------------------------------------------------------------------------------
def d_close():
    camera = h.view().getCameraNode()
    picture()
    state["seen"]["draw"] = 0
    picture()
    whole = state["seen"]["draw"]
    if hasattr(camera, "height"):
        camera.height.setValue(camera.height.getValue() / 12)
    picture()
    state["seen"]["draw"] = 0
    picture()
    near = state["seen"]["draw"]
    h.check("close up, what is off the screen is skipped", 0 < near < whole / 2,
            "%d pieces instead of %d" % (near, whole))
    h.fit()


# -- E ----------------------------------------------------------------------------------------
def e_look():
    was = built()
    vobj = body().ViewObject
    vobj.ShapeColor = (0.2, 0.6, 0.3)
    picture()
    Gui.Selection.addSelection(body())
    picture()
    Gui.Selection.clearSelection()
    vobj.Transparency = 30
    picture()
    vobj.Transparency = 0
    vobj.Visibility = False
    picture()
    vobj.Visibility = True
    picture()
    h.check("a new look builds nothing", built() == was and drawn_fast(), built() - was)


def e_change():
    was = built()
    ball = body()
    mesh = ball.Mesh.copy()
    mesh.translate(0, 0, 5)
    ball.Mesh = mesh
    h.check("a changed mesh is FreeCAD's at once", drawing() is None)
    picture()
    h.check("then built once", built() == was + 1 and drawn_fast(), built() - was)
    ball.ViewObject.Visibility = False
    mesh.translate(0, 0, -5)
    ball.Mesh = mesh
    picture()
    h.check("not while it is hidden", built() == was + 1, built() - was)
    ball.ViewObject.Visibility = True
    picture()
    h.check("when it is shown", built() == was + 2 and drawn_fast(), built() - was)


def e_delete():
    doc = App.ActiveDocument
    doc.openTransaction("delete")
    doc.removeObject("Ball")
    doc.commitTransaction()
    h.check("nothing is kept of a deleted body",
            (doc.Name, "Ball") not in fast()._STATE["drawings"])
    doc.undo()


e_delete.done = lambda: drawn_fast()


# -- F ----------------------------------------------------------------------------------------
def note():
    from fission180 import mesh

    found = mesh.browser_note(body())
    return found[1] if found else None


def checked():
    from fission180 import mesh

    key = (App.ActiveDocument.Name, "Ball")
    note()
    return key in mesh._HEALTH


def f_note():
    h.check("a closed mesh has no warning", note() is None, note())
    mesh = body().Mesh.copy()
    mesh.removeFacets([1234])
    body().Mesh = mesh


f_note.ready = checked


def reports():
    from fission180 import export_report_ui

    return list(export_report_ui.recent())[state["reports"]:]


def f_holed():
    from fission180 import export_report_ui, insert_ui

    h.check("a hole is told", "1 hole" in str(note()), note())
    state["reports"] = len(export_report_ui.recent())
    mesh = body().Mesh.copy()
    mesh.removeFacets([70000])
    body().Mesh = mesh
    insert_ui.report_mesh_import("ball.stl", body().Mesh, "Millimeter", body())
    h.check("the report waits for the check", reports() == [], reports())


f_holed.ready = checked


def f_report():
    found = str(reports())
    h.check("the report counts the open edges", "6 " in found and "edge" in found, found)


f_report.ready = checked


# -- G ----------------------------------------------------------------------------------------
def g_ghost():
    from fission180 import hover_ghost
    from pivy import coin

    was = built()
    ball = body()
    buffers = drawing().fast
    ball.Placement = App.Placement(V(7, 0, 0), App.Rotation(V(0, 0, 1), 30))
    ball.ViewObject.Visibility = False
    hover_ghost.show(ball)
    ghost = hover_ghost.node()
    if h.check("the hidden body has a ghost", ghost is not None):
        search = coin.SoSearchAction()
        search.setNode(buffers)
        search.apply(ghost)
        h.check("made of the buffers it is drawn with", search.getPath() is not None)
        action = coin.SoGetBoundingBoxAction(h.view().getViewer().getSoRenderManager()
                                             .getViewportRegion())
        action.apply(ghost)
        middle = action.getBoundingBox().getCenter().getValue()
        h.check("where the body is", (V(*middle) - V(7, 0, 0)).Length < 0.2, middle)
    hover_ghost.hide()
    ball.ViewObject.Visibility = True
    ball.Placement = App.Placement()
    h.check("nothing is built for it", built() == was, built() - was)


# -- H ----------------------------------------------------------------------------------------
class Eye:
    """Whether the body is ready when FreeCAD, still reading the file, opens its eye: the
    view may be drawn right after."""

    def __init__(self):
        self.ready = []

    def slotChangedObject(self, obj, prop):
        if prop == "Visibility" and obj.Name == "Ball" and obj.Mesh.CountFacets:
            if obj.Visibility and obj.Document.Restoring:
                self.ready.append(drawn_fast(obj))


def h_reopen():
    path = os.path.join(i.OUT, "mesh_big_view.FCStd")
    doc = App.ActiveDocument
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    h.check("a closed design leaves nothing", not fast()._STATE["drawings"],
            list(fast()._STATE["drawings"]))
    was = built()
    eye = Eye()
    App.addDocumentObserver(eye)
    try:
        App.openDocument(path)
    finally:
        App.removeDocumentObserver(eye)
    h.check("ready before its first picture", eye.ready[-1:] == [True], eye.ready)
    h.check("opened: drawn fast", drawn_fast(), fast().COUNTS)
    h.check("built once", built() == was + 1, built() - was)


# -- I ----------------------------------------------------------------------------------------
def names(obj):
    from pivy import coin

    search = coin.SoSearchAction()
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.setType(coin.SoNode.getClassTypeId())
    search.apply(obj.ViewObject.RootNode)
    paths = search.getPaths()
    return [paths[k].getTail().getTypeId().getName().getString() for k in range(paths.getLength())]


def i_off():
    body().ViewObject.Coloring = False
    picture()
    fast().disable()
    left = names(body())
    h.check("none of our nodes is left", "FaceSet" not in left and "PackedColor" not in left, left)
    plain = App.ActiveDocument.addObject("Mesh::Feature", "Plain")
    plain.Mesh = body().Mesh
    h.check("FreeCAD's are in their places", names(plain) == left, (left, names(plain)))
    fast().enable()


h.run(
    "mesh_big_view",
    [i.new_design("MeshBig"), a_make, a_check, b_plain, b_modes, b_section, b_groups, b_clear,
     c_pick, c_click, c_check, c_box(corners(R), False, most=20), c_boxed("a window round it", True),
     c_box([V(0, 0, 0), V(0, 0, 3 * R)], False), c_boxed("a window over half of it", False),
     c_box([V(0, 0, 0.8 * R), V(0, 0, 3 * R)], True), c_boxed("a crossing over its top", True),
     c_all_off, c_box(corners(R), False), c_boxed("all mesh bodies hidden", False), c_all_on,
     d_close, e_look, e_change, e_delete, f_note, f_holed, f_report,
     g_ghost, h_reopen, i_off],
    paced_by="state",
)
