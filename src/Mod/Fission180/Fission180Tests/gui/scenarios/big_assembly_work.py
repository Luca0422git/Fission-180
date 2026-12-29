# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much work a big assembly makes, counted, not timed (a clock says little on a busy machine):
120 loose parts of three shapes in six components, saved, opened and used.

  A  opening: the timeline's step buttons are laid out once (each was moved for every other one
     shown: 60 moves a button here, 240 with 500 parts); the seam lines are looked for once for each
     shape, not for each of its copies
  B  hiding a part: the timeline does not read the design again
  C  a section: a boolean only for the parts it can meet (one row of 12, of 120)
  D  a selection box round all: the browser reads the selection once or twice, not once for each
     of the 1,760 faces and edges
  F  a box over selection_ui.MANY faces and edges takes the parts as whole bodies (FreeCAD needs
     minutes for tens of thousands), unless the Bodies filter is off
  G  a box whose side goes through one column of the parts: only the outlines at that side are followed
  I  a box round all without Select Through: what shows is told in one go, the 3D view is hardly asked
  H  the pointer moving: only the sketches that show are looked at, not every hidden one
  E  every part is kept by the graphics card (draw_cache)

By hand: a box has 6 faces and 12 edges; a cylinder 3 and 3 less its seam, 2; a plate with a
hole 7 and 15 less the hole's seam, 14. 40 of each: 40 x (18 + 5 + 21) = 1,760."""

import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore

from Fission180Tests.gui import harness as h
from Fission180Tests.gui import selection_input as si

V = App.Vector
N = 120
st = {"undo": [], "moves": 0, "alone": 0, "reads": 0, "cuts": 0, "syncs": 0, "faces": 0, "edges": 0, "sketches": 0, "asked": 0}


def count(module, name, key):
    """Every call of module.name adds one to st[key]."""
    real = getattr(module, name)
    st["undo"].append((module, name, real))

    def counted(*args, **kwargs):
        st[key] += 1
        return real(*args, **kwargs)

    setattr(module, name, counted)


def mend():
    while st["undo"]:
        module, name, real = st["undo"].pop()
        setattr(module, name, real)


def parts():
    import Part

    from fission180 import components

    doc = App.newDocument("BigWork")
    plate = Part.makeBox(16, 12, 4).cut(Part.makeCylinder(3, 4, V(8, 6, 0)))
    shapes = [Part.makeBox(12, 10, 8), Part.makeCylinder(5, 14), plate]
    holder = None
    for i in range(N):
        if i % 20 == 0:
            holder = components.new_component(doc, "Set%d" % (i // 20))
        part = doc.addObject("Part::Feature", "Part%03d" % i)
        part.Shape = shapes[i % 3].copy()
        part.Placement.Base = V(25 * (i % 12), 25 * (i // 12), 0)
        holder.addObject(part)
    doc.recompute()
    st["path"] = os.path.join(tempfile.mkdtemp(prefix="big-work-"), "work.FCStd")
    doc.saveAs(st["path"])
    App.closeDocument(doc.Name)


parts.done = lambda: not App.listDocuments()
parts.done_what = "the design to be saved and closed"


def a_open():
    from fission180 import seam_edges, timeline_ui

    seam_edges._TWINS.clear()
    del seam_edges._LAST[:]
    count(seam_edges, "hidden", "alone")
    real = timeline_ui._ItemButton.event

    def event(self, e):
        st["moves"] += e.type() == QtCore.QEvent.Move
        return real(self, e)

    st["undo"].append((timeline_ui._ItemButton, "event", real))
    timeline_ui._ItemButton.event = event
    App.openDocument(st["path"])


def kept():
    from pivy import coin

    from fission180 import draw_cache

    doc = App.ActiveDocument
    return doc is not None and sum(
        o.ViewObject.RootNode.renderCaching.getValue() == coin.SoSeparator.ON
        for o in draw_cache.drawn(doc)
    )


a_open.done = lambda: kept() == N
a_open.done_what = "all parts to be drawn and kept by the graphics card"


def a_check():
    mend()
    steps = N + 6
    h.check("A a step's button is moved a few times", st["moves"] <= 8 * steps, st["moves"] / steps)
    h.check("A seams looked for once a shape", 1 <= st["alone"] <= 6, st["alone"])
    h.view().viewTop()
    h.fit(iso=False)


def b_hide():
    from fission180 import doc_epoch, timeline_ops, timeline_ui

    count(timeline_ops, "timeline", "reads")
    bar = timeline_ui.widget()
    clock = bar._gate.clock
    bar._gate.clock = lambda: 0.0  # (a read every 5 s whatever happens is not what is asked here)
    try:
        bar.refresh()
        h.check("B (the timeline has read the design once)", st["reads"] == 1, st["reads"])
        before = doc_epoch.key()
        App.ActiveDocument.Part005.ViewObject.Visibility = False
        h.check("B (the browser is told)", doc_epoch.key() != before)
        bar._poll()
        h.check("B hiding a part: the timeline does not read it again", st["reads"] == 1, st["reads"])
        App.ActiveDocument.Part005.Label = "Renamed"
        bar._poll()
        h.check("B a new name: it does", st["reads"] == 2, st["reads"])
    finally:
        bar._gate.clock = clock
        bar._gate.forget()
    App.ActiveDocument.Part005.ViewObject.Visibility = True


def c_section():
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    count(section, "_big_face", "cuts")
    # the front face of the box Part036, the fourth row's first: y = 75, the cut 3 behind it
    faces = doc.Part036.Shape.Faces
    front = [i for i, f in enumerate(faces) if abs(f.CenterOfMass.y - 75) < 1e-6][0] + 1
    cut = section.make(doc, (doc.Part036, "Face%d" % front), {"distance": -3.0})
    section_ui.make_view(cut)
    doc.recompute()
    st["cut"] = cut


def c_check():
    y = st["cut"].CutPlacement.Base.y
    h.check("C the cut goes through the fourth row", abs(y - 78) < 1e-6, y)
    # (cylinders stand 5 to each side of their place: none of another row is near y = 78)
    h.check("C cut faces worked out for its 12 parts only", st["cuts"] == 12, st["cuts"])
    mend()
    App.ActiveDocument.removeObject(st["cut"].Name)
    App.ActiveDocument.recompute()


c_check.done = lambda: kept() == N
c_check.done_what = "the parts to be kept again without the section"


def d_box():
    from fission180 import browser_ui

    count(browser_ui.BrowserWidget, "_sync_selection", "syncs")
    box = App.BoundBox()
    for obj in App.ActiveDocument.Objects:
        if obj.TypeId == "Part::Feature":
            box.add(obj.Shape.BoundBox)
    si.box_around([V(x, y, 0) for x in (box.XMin, box.XMax) for y in (box.YMin, box.YMax)], margin=14)


def picked():
    return sum(len(s.SubElementNames) for s in Gui.Selection.getSelectionEx())


d_box.done = lambda: picked() == 1760
d_box.done_what = "all 1,760 faces and edges to be selected"


def d_check():
    h.check("D the browser read the selection a few times", st["syncs"] <= 6, st["syncs"])
    mend()
    Gui.Selection.clearSelection()


def many_box():
    """The same box, with a limit this design is over: whole bodies, and quickly."""
    from fission180 import selection_ui

    st["undo"].append((selection_ui, "MANY", selection_ui.MANY))
    selection_ui.MANY = 1759
    d_box()


def bodies_picked():
    return [s for s in Gui.Selection.getSelectionEx() if not s.SubElementNames]


many_box.done = lambda: len(bodies_picked()) == N
many_box.done_what = "the 120 parts to be selected as whole bodies"


def f_check():
    h.check("F no face or edge beside them", picked() == 0, picked())
    Gui.Selection.clearSelection()
    si.selection_ui().set_filter("bodies", False)
    d_box()


f_check.done = lambda: picked() == 1760
f_check.done_what = "every face and edge again, with the Bodies filter off"


def f_end():
    h.check("F without the Bodies filter no whole body", not bodies_picked())
    si.selection_ui().set_filter("bodies", True)
    mend()
    Gui.Selection.clearSelection()


def g_cut_box():
    """x = 131 goes through the sixth column's plates (x 125 to 141, the hole from 130 to 136). Taken by
    hand: five whole columns, 10 x (18 + 5 + 21 + 18 + 5) = 670, and of each plate cut the face at x = 125
    and its four edges, 10 x 5 = 50."""
    from fission180 import selection_ui

    count(selection_ui, "_face_geometry", "faces")
    count(selection_ui, "_edge_points", "edges")
    x0, y0, _x1, y1 = si.screen_rect([V(x, y, 0) for x in (0, 292) for y in (0, 250)], 14)
    side = h.screen_point(V(131, 125, 4)).x()
    si.drag_box(x0, y0, side, y1)


g_cut_box.done = lambda: picked() == 720
g_cut_box.done_what = "the 720 faces and edges left of the side"


def g_check():
    # of a plate's 7 faces the side goes through 5 (top, bottom, front, back, the hole); of its 14 edges
    # 4 long ones and the 2 circles (and _face_geometry follows the 22 edges of those 5 faces itself)
    h.check("G outlines of the faces at the side only", 0 < st["faces"] <= 50, st["faces"])
    h.check("G edges at the side only", 0 < st["edges"] <= 10 * (6 + 22), st["edges"])
    mend()
    Gui.Selection.clearSelection()


def i_seen_box():
    from fission180 import selection_ui

    selection_ui.set_select_through(False)
    count(selection_ui, "_is_visible", "asked")
    d_box()


def by_height():
    """How many of the flat faces selected look up, and how many down."""
    ways = [0, 0]
    for sel in Gui.Selection.getSelectionEx():
        for face in sel.SubObjects:
            if face.ShapeType == "Face" and abs(face.normalAt(0, 0).z) > 0.9:
                ways[face.normalAt(0, 0).z < 0] += 1
    return tuple(ways)


i_seen_box.done = lambda: by_height()[0] == N
i_seen_box.done_what = "the 120 tops to be selected"


def i_check():
    from fission180 import selection_ui

    h.check("I no underside", by_height()[1] == 0, by_height())
    h.check("I the 3D view asked about few of the 1,760", st["asked"] <= 60, st["asked"])
    selection_ui.set_select_through(True)
    mend()
    Gui.Selection.clearSelection()


def h_pointer():
    from fission180 import sketch_area_pick

    doc = App.ActiveDocument
    for i in range(30):
        sketch = doc.addObject("Sketcher::SketchObject", "Drawn%02d" % i)
        sketch.ViewObject.Visibility = i == 7
    doc.recompute()
    count(sketch_area_pick, "_nodes", "sketches")
    sketch_area_pick._state["sig"] = None
    sketch_area_pick.update(force=False)
    h.check("H a move looks at the one sketch that shows", st["sketches"] == 1, st["sketches"])
    sketch_area_pick.update()
    h.check("H a click looks at them all", st["sketches"] == 31, st["sketches"])

    def looked(_what, change=lambda: None, force=True):
        st["sketches"] = 0
        change()
        sketch_area_pick.update(force)
        return st["sketches"]

    def let_through():
        """The areas that let a click through, of the sketches that show."""
        nodes = sketch_area_pick._state["nodes"]
        return [n for n in shown if not nodes[(doc.Name, n)].pick.style.isIgnored()]

    view = Gui.ActiveDocument.ActiveView
    camera = view.getCamera()
    drawn, other = doc.getObject("Drawn07"), doc.getObject("Drawn03")
    front = sketch_area_pick._state["nodes"][(doc.Name, "Drawn07")].front.translation
    h.check("H the same click again looks at none", looked("again") == 0, st["sketches"])
    before = front.getValue()[2]
    turned = App.Rotation(V(1, 0, 0), 20) * view.getCameraOrientation()
    looked("another view", lambda: view.setCameraOrientation(turned), force=False)
    h.check("H a move after a turn of the view looks at the one", st["sketches"] == 1, st["sketches"])
    n = looked("turned back", lambda: view.setCamera(camera))
    h.check("H turned back: a click looks at all, and the sketch stands as before",
            n == 30 and abs(front.getValue()[2] - before) < 1e-9, (n, before, front.getValue()[2]))
    n = looked("one shows", lambda: setattr(other.ViewObject, "Visibility", True))
    shown = ["Drawn03", "Drawn07"]
    h.check("H another one shows: looked at", n == 30 and not let_through(), (n, let_through()))
    was = sketch_area_pick.mode
    sketch_area_pick.mode = lambda gdoc=None: sketch_area_pick.OTHER  # (as while a sketch is open)
    try:
        n = looked("a sketch open")
        h.check("H in a sketch: the areas let clicks through", n == 30 and let_through() == shown, (n, let_through()))
        n = looked("a line drawn", lambda: drawn.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 0, 0)), False))
        h.check("H a line drawn: only what it changed is looked at", 1 <= n <= 3, n)
        n = looked("a third shows", lambda: setattr(doc.getObject("Drawn11").ViewObject, "Visibility", True))
        shown.append("Drawn11")
        h.check("H one that shows meanwhile lets clicks through too",
                1 <= n <= 3 and let_through() == shown, (n, let_through()))
    finally:
        sketch_area_pick.mode = was
    n = looked("closed")
    h.check("H the sketch closed: the areas take clicks again", n == 30 and not let_through(), (n, let_through()))
    mend()


h.run(
    "big_assembly_work",
    [parts, a_open, a_check, b_hide, c_section, c_check, d_box, d_check, many_box, f_check, f_end,
     g_cut_box, g_check, i_seen_box, i_check, h_pointer],
    paced_by="state",
)
