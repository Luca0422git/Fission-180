# SPDX-License-Identifier: LGPL-2.1-or-later
"""INSPECT on parts in moved components and on a mesh body (2026-12-22), real clicks.

Plate 80 x 50 x 8 from the origin with two through holes, r 5 at (15, 25) and r 8 at (60, 25), in
its own component; Post 20 x 20 x 30, made at the origin, its component moved to (90, 15, 13); a
mesh cube of 20 at x -40 .. -20, y 15 .. 35, z 0 .. 20.

  A  Measure (I), Selection Filter Body: the Plate and the Post: 10 along X and 5 up apart,
     sqrt(125) = 11.180 (it read 0.000: the Post was measured where it was modelled)
  B  Face/Edge/Vertex: the rims of the two holes: Distance 45 - 5 - 8 = 32, Center to Center 45
  C  Body filter: the mesh cube: 8000 mm3, 2400 mm2; Face/Edge/Vertex: a click near its corner
     (-20, 15, 20) reads that corner
  D  Section Analysis on the Post's own XZ plane, moved to its middle (y = 25): cut faces of the
     Plate, the Post and the mesh cube (20 x 20); the mesh is really cut on the screen
  E  the Post's component moved 5 along Y without a recompute, as a joint moves it: the cut goes
     along (y = 30), and so do the zebra stripes on the Post; Undo: both back
  F  INSPECT > Interference: the two components clicked in the browser: their two bodies; the
     Plate's component clicked again: only the Post left; again: both; Compute: no overlap
  G  the mesh cube's row right-clicked > Properties: Volume 8000, Area 2400, its Mesh Analysis
"""

import FreeCAD as App
import FreeCADGui as Gui

from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import dialog_input as di
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import inspect_steps as ins

V = App.Vector
st = {}


def new_design():
    import MeshPart
    import Part

    s.new_design("InspectDepth")()
    doc = App.ActiveDocument
    plate = Part.makeBox(80, 50, 8)
    for radius, x in ((5, 15), (8, 60)):
        plate = plate.cut(Part.makeCylinder(radius, 8, V(x, 25, 0)))
    for name, shape in (("Plate", plate), ("Post", Part.makeBox(20, 20, 30))):
        part = doc.addObject("App::Part", name + "Component")
        body = doc.addObject("PartDesign::Body", name)
        raw = doc.addObject("Part::Feature", name + "Raw")
        raw.Shape = shape
        raw.ViewObject.Visibility = False
        body.BaseFeature = raw
        part.addObject(body)
        st[name], st[name + "Part"] = body, part
    st["PostPart"].Placement.Base = V(90, 15, 13)
    cube = doc.addObject("Mesh::Feature", "Cube")
    box = Part.makeBox(20, 20, 20)
    cube.Mesh = MeshPart.meshFromShape(Shape=box, LinearDeflection=0.1, AngularDeflection=0.5)
    cube.Placement.Base = V(-40, 15, 0)
    st["Cube"] = cube
    doc.recompute()
    h.fit()


def values():
    p = b.active_panel()
    return p.values() if p is not None and hasattr(p, "values") else {}


def measure():
    h.click_empty()
    h.press("i")


def use(name):
    def choose():
        h.check("%s filter" % name, di.choose(b.active_panel().filter, name))

    choose.__name__ = "use_" + name[:4]
    return choose


def click(x, y, z):
    def there():
        h.click(V(x, y, z))

    there.__name__ = "click_%g_%g_%g" % (x, y, z)
    return there


def rim(x, y, z):
    def there():
        h.click_edge(V(x, y, z))

    there.__name__ = "rim_%g_%g_%g" % (x, y, z)
    return there


def shows(what, section, **rows):
    def check():
        got = values().get(section, {})
        want = {name.replace("_", " "): text for name, text in rows.items()}
        h.check(what, all(got.get(k) == t for k, t in want.items()), values())

    return check


def again():
    p = b.active_panel()
    p._restart()


def close():
    h.task_button("Close")


# -- D, E -----------------------------------------------------------------------------------------
def d_section():
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    plane = [o for o in st["PostPart"].Origin.OriginFeatures if o.Role == "XZ_Plane"][0]
    st["sign"] = 1 if plane.getGlobalPlacement().Rotation.multVec(V(0, 0, 1)).y > 0 else -1
    doc.openTransaction("Section Analysis")
    st["cut_ref"] = (plane, "")
    st["cut"] = section.make(doc, st["cut_ref"], {"distance": 10.0 * st["sign"]})
    section_ui.make_view(st["cut"])
    doc.recompute()
    doc.commitTransaction()


def faces():
    """[(x min, x max, z min, z max, y)] of the cut faces drawn, left to right."""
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
        for n in nodes:
            if n.isOfType(coin.SoCoordinate3.getClassTypeId()):
                p = [q.getValue() for q in n.point.getValues()]
                xs, ys, zs = zip(*p)
                box = (min(xs), max(xs), min(zs), max(zs), ys[0])
                found.append(tuple(round(c, 1) for c in box))
    return sorted(found)


def cut_at(what, y):
    want = [
        (-40.0, -20.0, 0.0, 20.0, y),
        (0.0, 80.0, 0.0, 8.0, y),
        (90.0, 110.0, 13.0, 43.0, y),
    ]

    def check():
        got = faces()
        ends = {}
        for x0, x1, z0, z1, at in got:  # (the holes split the Plate's cut)
            key = "mesh" if x1 < 0 else "plate" if x1 <= 80 else "post"
            old = ends.get(key, (x0, x1, z0, z1, at))
            ends[key] = (min(old[0], x0), max(old[1], x1), min(old[2], z0), max(old[3], z1), at)
        h.check(what, sorted(ends.values()) == want, got)

    return check


def d_mesh_cut():
    """The mesh cube's own display is clipped at the cut, the side the camera is on gone."""
    from fission180 import section_ui

    clips = section_ui._clip_nodes(st["Cube"].ViewObject.RootNode)
    h.check("D one clip on the mesh cube", len(clips) == 1, len(clips))
    if clips:
        plane = clips[0].plane.getValue()
        h.check("D at y = 25", abs(abs(plane.getDistanceFromOrigin()) - 25) < 1e-4, plane)
    h.shot("1-cut-with-a-mesh")


def d_kept():
    """Anything that changes puts the cut display in order again: a body that stands where it did is not cut again
    (one in a component that was moved always was)."""
    from fission180 import section, section_ui

    asked, real = [], section.cap_faces
    section.cap_faces = lambda *args: asked.append(1) or real(*args)
    try:
        section_ui.refresh(App.ActiveDocument)
    finally:
        section.cap_faces = real
    h.check("D no body is cut again", asked == [], len(asked))


def _cut_moved(distance):
    """The cut as a drag moves it, in a design that takes long: one body at once; {how many are cut, how many wait}."""
    from fission180 import section, section_ui

    doc = App.ActiveDocument
    section_ui.FIRST_S = section_ui.PIECE_S = 0.0
    section.update(st["cut"], st["cut_ref"], {"distance": distance * st["sign"]})
    doc.recompute()
    section_ui.refresh(doc)
    proxy = st["cut"].ViewObject.Proxy
    return len(proxy._caps), len(proxy._left or [])


def d_moved():
    from fission180 import section_ui

    st["times"] = (section_ui.FIRST_S, section_ui.PIECE_S)
    got = _cut_moved(12.0)
    h.check("D moved: one body is cut at once, two wait for their turn", got == (1, 2), got)


def d_picture():
    from fission180 import section_ui, view_effects

    got = _cut_moved(10.0)
    with view_effects.in_pictures(Gui.ActiveDocument.ActiveView):
        ready = st["cut"].ViewObject.Proxy._left is None
    h.check("D a picture waits for all of them", got == (1, 2) and ready, (got, ready))
    section_ui.FIRST_S, section_ui.PIECE_S = st["times"]


def e_zebra():
    from fission180 import surface_analysis as sa
    from fission180 import surface_analysis_ui

    doc = App.ActiveDocument
    doc.openTransaction("Zebra Analysis")
    st["zebra"] = sa.make(doc, sa.ZEBRA)
    sa.set_targets(st["zebra"], [(st["Post"], [])])
    surface_analysis_ui.make_view(st["zebra"])
    doc.recompute()
    doc.commitTransaction()


def e_move():
    doc = App.ActiveDocument
    doc.openTransaction("Move")
    st["PostPart"].Placement.Base = V(90, 20, 13)
    doc.commitTransaction()


def stripes_at(what, y):
    from pivy import coin

    def check():
        search = coin.SoSearchAction()
        search.setType(coin.SoTransform.getClassTypeId())
        search.setInterest(coin.SoSearchAction.FIRST)
        search.setSearchingAll(True)
        search.apply(st["zebra"].ViewObject.Proxy.content)
        path = search.getPath()
        at = path.getTail().translation.getValue().getValue() if path is not None else None
        h.check(what, at is not None and abs(at[1] - y) < 1e-4, at)

    return check


def undo():
    ins.undo()


# -- F --------------------------------------------------------------------------------------------
def f_start():
    h.click_empty()
    ins.menu("INSPECT", "Interference")


def f_component(label):
    def click_component():
        from Fission180Tests.gui import timeline_input as ti

        ti.click_row(label)

    click_component.__name__ = "click_" + label
    return click_component


def f_picked(what, *names):
    def check():
        p = b.active_panel()
        got = sorted(o.Name for o in getattr(p, "picked", []))
        h.check(what, got == sorted(names), got)

    return check


def f_compute():
    di.click(b.active_panel().compute)


def f_none():
    p = b.active_panel()
    h.check("F nothing overlaps", p.computed and p.rows() == [], p.rows())


# -- G --------------------------------------------------------------------------------------------
def g_properties():
    from Fission180Tests.gui import timeline_input as ti

    h.task_button("Cancel")
    ti.row_menu("Cube", "Properties")


def g_shown():
    from fission180 import properties_ui

    p = properties_ui.dialog()
    h.check("G Properties opens", p is not None)
    if p is None:
        return
    h.check("G its volume", str(p.value("Physical", "Volume")).startswith("8000"), p.values)
    h.check("G its area", str(p.value("Physical", "Area")).startswith("2400"), p.values)
    h.check("G closed", p.value("Mesh Analysis", "Closed") == "Yes", p.values)
    h.shot("2-mesh-properties")
    p.close()


h.run(
    "inspect_depth_moved",
    [
        new_design,
        measure,
        use("Body"),
        click(30, 10, 8),
        click(100, 25, 43),
        shows("A body to body", "Results", Distance="11.180 mm", Delta_X="10.000 mm"),
        again,
        use("Face/Edge/Vertex"),
        rim(15, 20, 8),
        rim(60, 17, 8),
        shows("B two rims", "Results", Distance="32.000 mm", Center_to_Center="45.000 mm"),
        again,
        click(-21, 16, 20),
        shows("C a corner of the mesh", "Selection 1", X="-20.000 mm", Y="15.000 mm", Z="20.000 mm"),
        again,
        use("Body"),
        click(-30, 25, 20),
        shows("C the mesh", "Selection 1", Volume="8000.000 mm^3", Area="2400.000 mm^2"),
        close,
        d_section,
        cut_at("D cut faces of all three", 25.0),
        d_mesh_cut,
        d_kept,
        d_moved,
        cut_at("D the others followed", 27.0),
        d_picture,
        cut_at("D as it was", 25.0),
        e_zebra,
        stripes_at("E the stripes on the Post", 15),
        e_move,
        cut_at("E the cut went along", 30.0),
        stripes_at("E and the stripes", 20),
        undo,
        cut_at("E Undo: back", 25.0),
        stripes_at("E Undo: the stripes too", 15),
        f_start,
        f_component("PlateComponent"),
        f_component("PostComponent"),
        f_picked("F both components' bodies", "Plate", "Post"),
        f_component("PlateComponent"),
        f_picked("F the Plate dropped", "Post"),
        f_component("PlateComponent"),
        f_picked("F and back", "Plate", "Post"),
        f_compute,
        f_none,
        g_properties,
        g_shown,
    ],
    paced_by="state",
)
