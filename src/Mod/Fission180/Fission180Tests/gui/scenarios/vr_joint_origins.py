# SPDX-License-Identifier: LGPL-2.1-or-later
"""The joints' origins in VR (fission180/vr_scene.py, _Markers), with the pretend headset. An
big assembly has hundreds of these small axes, and VR gave each its size by hand for every picture:
27 ms, where the Quest has 14 for the whole picture (2026-12-29). Now they share one scale.

A  Three blocks and four joints, two of them with their origins on the same spots: VR takes every
   origin the design shows as one (none is sized by hand), and a picture sets one number.
B  Drawn (VR's own OpenGL context, an eye's camera), near and far, at 1:1 and at twice the size:
   every origin has the size a handle has in the headset (vr_scene_core.DEG_PER_PX a pixel). The
   picture is the one with FreeCAD's own markers in their place, to the last pixel (origin_marker).
C  The laser on the tip of an origin's axis hits it as drawn; beside it, it does not. Of the origins
   on one spot only one is given a size for that, the ones far from the laser none.
D  A joint hidden: its origins are given back as they were at the next search; shown: taken again.
E  What VR finds in the scene by looking only at what changed (vr_scene_find) is what a search of all of
   it finds: a part hidden, moved, added, deleted, Undo, a sketch with its sizes opened and closed.
F  VR closed: nothing of VR's is left in them, and the desktop draws them at its own size.
"""

import math
import os

import FreeCAD as App
import FreeCADGui as Gui
import Part
import Sketcher
from PySide6 import QtCore

from Fission180Tests.gui import fake_xr, vr_drive
from Fission180Tests.gui import harness as h
from Fission180Tests.gui.origin_steps import change_to, far_off, kinds

V = App.Vector
S = {}
EYE_PX = 800


def scene():
    from fission180 import vr_scene

    return vr_scene._STATE["scene"]


def build():
    from fission180 import components, joints

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument("Origins")
    parts = []
    for k in range(3):
        part = components.new_component(doc, "Block%d" % (k + 1))
        part.Placement.Base = V(60 * k, 0, 0)
        box = components.new_body_in(doc, part).newObject("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 20, 20, 10
        parts.append(part)
    doc.recompute()
    picks = [joints.Pick(p, components.bodies_in(doc, p)[0], "Face6") for p in parts]
    S["joints"] = []
    for one, two in ((0, 1), (0, 1), (1, 2), (1, 2)):
        snap = joints.snap_candidates(picks[two])[0]
        S["joints"].append(joints.create_as_built_joint(doc, "revolute", parts[one], parts[two], picks[two], snap))
    doc.recompute()
    components.set_active(None, doc)
    h.fit()


def shown_origins():
    """The SoShapeScales of the design that show, found by the test itself: [(kit, its path)]."""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoShapeScale"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(h.view().getSceneGraph())
    return [search.getPaths()[i].copy() for i in range(search.getPaths().getLength())]


def inside(name):
    from pivy import coin

    search = coin.SoSearchAction()
    search.setName(coin.SbName(name))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    was = coin.SoBaseKit.isSearchingChildren()
    coin.SoBaseKit.setSearchingChildren(True)
    try:
        search.apply(h.view().getSceneGraph())
    finally:
        coin.SoBaseKit.setSearchingChildren(was)
    return search.getPaths().getLength()


def tick(times=1):
    from fission180 import vr_view

    for _ in range(times):
        vr_view._tick()


def a_taken():
    from fission180 import vr_input, vr_scene, vr_view

    S["origins"] = len(shown_origins())
    h.check("A the design shows its joints' origins", S["origins"] >= 8, S["origins"])
    vr_view.XR_MODULE = fake_xr.FakeXR(waking=0)
    vr_input.TEST = vr_drive.Hands()
    h.check("A VR starts", vr_view.start())
    vr_view.STATE["timer"].stop()  # (the test makes the pictures)
    tick(2)
    markers = scene().markers
    taken()
    h.check("A every origin shares the one scale", len(S["kits"]) == S["origins"] and not scene().kits,
            (len(S["kits"]), S["origins"], len(scene().kits)))
    S["caching"] = dict(markers.caching)
    touched = []
    plain = vr_scene._Kit.centre
    vr_scene._Kit.centre = lambda kit, *args: touched.append(kit) or plain(kit, *args)
    try:
        tick(3)
    finally:
        vr_scene._Kit.centre = plain
    h.check("A a picture looks at none of them on its own", not touched, len(touched))
    h.check("A between pictures the shared scale is 1", tuple(markers.scale.getValue().getValue()) == (1.0, 1.0, 1.0),
            tuple(markers.scale.getValue().getValue()))


def draw_eye():
    """The room as an eye of the headset draws it (90 degrees wide, EYE_PX across), in VR's own
    OpenGL context."""
    from fission180 import vr_view
    from pivy import coin
    from PySide6 import QtOpenGL

    gl, frame = vr_view.STATE["gl"], vr_view.STATE["ctx"].frame
    place, turn = frame.head
    root = coin.SoSeparator()
    root.ref()
    camera = coin.SoPerspectiveCamera()
    camera.position.setValue(*place)
    camera.orientation.setValue(*turn)
    camera.nearDistance, camera.farDistance = 0.02, 200.0
    camera.heightAngle = math.radians(90.0)
    root.addChild(camera)
    root.addChild(vr_view.STATE["ctx"].room.root)
    gl.makeCurrent()
    try:
        target = QtOpenGL.QOpenGLFramebufferObject(EYE_PX, EYE_PX, QtOpenGL.QOpenGLFramebufferObject.Depth)
        target.bind()
        action = coin.SoGLRenderAction(coin.SbViewportRegion(EYE_PX, EYE_PX))
        action.setCacheContext(S.setdefault("cache", coin.SoGLCacheContextElement.getUniqueCacheContext()))
        action.setTransparencyType(coin.SoGLRenderAction.SORTED_OBJECT_BLEND)
        with scene().drawing():
            action.apply(root)
            shared = scene().markers.scale.getValue().getValue()[0]
            sizes = [(kit, kit.inner_scale.getValue().getValue()[0] * shared) for kit in S["kits"]]
        target.release()
        picture = target.toImage()
        target = None
    finally:
        gl.doneCurrent()
        root.unref()
    return sizes, picture


def b_drawn():
    from fission180 import vr_scene, vr_scene_core, vr_view

    world = vr_view.STATE["ctx"].world
    before = world.scale, world.position
    for scale, ahead in ((1.0, 0.4), (1.0, 2.0), (2.0, 0.7)):
        world.scale = scale
        world.position = (0.0, 1.5, -ahead)
        tick()
        draw_eye()  # (the first one measures the eye's pixel)
        sizes, picture = draw_eye()
        off = []
        for kit, drawn in sizes:
            centre = kit.centre(scene().coin, scene()._matrix)
            depth = vr_scene_core.depth_ahead(world.to_room(centre), *scene().head)
            off.append(drawn / (vr_scene_core.mm_per_px(depth, scale) * 40.0) - 1.0)
        h.check("B %g m away at %g:1 every origin is drawn at a handle's size" % (ahead, scale),
                off and max(map(abs, off)) < 0.05,  # (Coin's own is up to 3 % less beside the middle)
                (min(off), max(off)))
        picture.save(os.path.join(h.OUT_DIR, "origins-%g-%g.png" % (ahead, scale)))
        S.setdefault("pictures", []).append((scale, ahead, painted(picture)))
    # the same pictures with each origin sized on its own, as every other handle is
    plain, vr_scene._Kit._marker = vr_scene._Kit._marker, lambda kit, coin: None
    try:
        forget_kits()
        h.check("B (each on its own)", len(scene().kits) == S["origins"] and not len(scene().markers), len(scene().kits))
        for scale, ahead, shared in S["pictures"]:
            world.scale, world.position = scale, (0.0, 1.5, -ahead)
            tick()
            draw_eye()
            _sizes, picture = draw_eye()
            picture.save(os.path.join(h.OUT_DIR, "origins-%g-%g-own.png" % (ahead, scale)))
            own = painted(picture)
            far = [name for name in set(own) | set(shared) if not alike(own.get(name), shared.get(name))]
            h.check("B %g m away at %g:1 the picture is the one of origins sized on their own" % (ahead, scale),
                    len(own) >= 3 and not far, (own, shared))
    finally:
        vr_scene._Kit._marker = plain
        forget_kits()
    # and with FreeCAD's own markers: four SoShapeScales for each origin
    ours, theirs = kinds()
    views = [(scale, ahead) for scale, ahead, _shared in S["pictures"]]
    mine = [seen_at(*view) for view in views]
    change_to(S["joints"], theirs)
    forget_kits()
    taken()
    h.check("B FreeCAD's own markers share the scale too", len(S["kits"]) == 4 * S["origins"] and not scene().kits,
            (len(S["kits"]), S["origins"], len(scene().kits)))
    wanted = [seen_at(*view) for view in views]
    change_to(S["joints"], ours)
    forget_kits()
    taken()
    for view, one, other in zip(views, mine, wanted):
        h.check("B %g m away at %g:1 the eye's picture is the one with FreeCAD's own markers" % view[::-1],
                far_off(one, other) == 0, far_off(one, other))
    world.scale, world.position = before
    tick()


def seen_at(scale, ahead):
    from fission180 import vr_view

    world = vr_view.STATE["ctx"].world
    world.scale, world.position = scale, (0.0, 1.5, -ahead)
    tick()
    draw_eye()
    return draw_eye()[1]


def taken():
    """The origins VR sizes together now."""
    S["kits"] = [kit for kits, _reach in scene().markers.groups.values() for kit in kits]


def forget_kits():
    """The next picture looks for the handles anew."""
    one = scene()
    one._let_go()
    one.found = None
    tick()


def painted(picture):
    """What is in the picture: {colour: (how many pixels, left, top, right, bottom)}."""
    found = {}
    for y in range(EYE_PX):
        for x in range(EYE_PX):
            colour = picture.pixelColor(x, y)
            if colour.alpha():
                count, left, top, right, bottom = found.get(colour.name(), (0, x, y, x, y))
                found[colour.name()] = (count + 1, min(left, x), min(top, y), max(right, x), max(bottom, y))
    return {name: value for name, value in found.items() if value[0] > 12}  # (not the odd pixel where two meet)


def alike(one, other):
    return one is not None and other is not None and all(abs(a - b) <= 2 for a, b in zip(one[1:], other[1:]))


def c_laser():
    from fission180 import vr_pointer, vr_view

    ctx, view, markers = vr_view.STATE["ctx"], h.view(), scene().markers
    ctx.world.scale, ctx.world.position = 1.0, (0.0, 1.5, -0.6)
    tick()
    places = markers.places(ctx.room.scene.getNodeId(), 0.0)
    h.check("C the origins on one spot count once", 2 <= len(places) < len(markers), (len(places), len(markers)))
    key, centre = max(places, key=lambda one: one[1][0])
    others = [c for k, c in places if k != key]
    per_px = scene().pixel_mm(view, centre)
    kit = markers.groups[key][0][0]
    markers.matrix.apply(kit.path)
    rows = [list(row) for row in markers.matrix.getMatrix().getValue()]
    turn = App.Matrix(*[float(value) for column in zip(*rows) for value in column])
    axis = turn.multVec(V(0, 0, 1)).sub(turn.multVec(V(0, 0, 0))).normalize()
    side = axis.cross(V(1, 0.3, 0.2)).normalize()
    tip = V(*centre) + axis * (per_px * 40 * 0.8)
    pointer = vr_pointer.Pointer(view)

    def look(point):
        start = point + side * 300.0
        pointer.move(tuple(start), tuple(side * -1.0), per_px)
        return pointer.hit

    given = []
    plain = markers.near
    markers.near = lambda *args: given.append(plain(*args)) or given[-1]
    try:
        hit = look(tip)
    finally:
        del markers.near
    h.check("C the laser hits an origin's axis near its tip", hit is not None and (V(*hit) - tip).Length < 3 * per_px,
            (hit, tuple(tip), per_px))
    h.check("C ... only the origins it passes near are given a size", given and len(given[0]) == 1,
            [len(g) for g in given])
    far = V(*centre) + axis * (per_px * 40 * 1.6)
    hit = look(far)
    h.check("C beyond the tip it does not", hit is None or (V(*hit) - far).Length > 3 * per_px, (hit, tuple(far)))
    pointer.leave()
    h.check("C the shared scale is 1 again", tuple(markers.scale.getValue().getValue()) == (1.0, 1.0, 1.0),
            tuple(markers.scale.getValue().getValue()))
    S["others"] = others


def d_hidden():
    joint = S["joints"][-1]
    markers = scene().markers
    gone = [kit for (_above, _size), (kits, _reach) in markers.groups.items() for kit in kits]
    count = len(gone)
    joint.ViewObject.Visibility = False
    scene().found = None  # (the next search now, not in REFRESH_S)
    tick()
    now = {id(kit) for kits, _reach in markers.groups.values() for kit in kits}
    back = [kit for kit in gone if id(kit) not in now]
    h.check("D a hidden joint's origins are given back", len(back) == 2 and count - len(now) == 2, (count, len(now)))
    h.check("D ... as they were", all(kit.kit.isNotifyEnabled() and kit.top.findChild(markers.node) < 0
                                      and kit.top.renderCaching.getValue() in S["caching"].values() for kit in back))
    joint.ViewObject.Visibility = True
    scene().found = None
    tick()
    h.check("D shown again: taken again", sum(len(kits) for kits, _r in markers.groups.values()) == count)


def searched(anew=False):
    """What VR's search finds in the design's scene: {what: [(way down, node)]}, and how many branches it searched."""
    from fission180 import vr_scene, vr_scene_find, vr_view

    finder = scene().finder
    if anew:
        finder = vr_scene_find.Finder(scene()._look_through, vr_scene._key, vr_scene.QUESTIONS, (vr_scene.ON_TOP,))
    before = finder.searched
    found = finder.find(vr_view.STATE["ctx"].room.scene)
    return {what: [(way, vr_scene._key(node)) for way, node in ways] for what, ways in found.items()}, finder.searched - before


def e_found():
    from fission180 import components, vr_scene, vr_view

    doc = App.ActiveDocument
    sizes = {}

    def after(what, act, most=6):
        act()
        doc.recompute()
        QtCore.QCoreApplication.processEvents()
        kept, branches = searched()
        anew, _ = searched(anew=True)
        sizes[what] = {question: len(ways) for question, ways in anew.items()}
        h.check("E %s: found as in a search of everything" % what, kept == anew,
                {q: (len(kept[q]), len(anew[q])) for q in anew})
        h.check("E %s: only the branches that changed are searched" % what, branches <= most, branches)

    part = doc.getObjectsByLabel("Block2")[0]
    after("nothing changed", lambda: None, 0)
    # (as closing a sketch does: all of the design changes at once, each part searched whole the first time)
    bodies = [obj for obj in doc.Objects if obj.TypeId == "PartDesign::Body"]
    finder, room = scene().finder, vr_view.STATE["ctx"].room.scene
    h.wait_for(lambda: tick() or not finder.know_more(room), "the design known beforehand")

    def all_of_it():
        for body in bodies:
            body.ViewObject.Visibility = not body.ViewObject.Visibility

    after("all bodies hidden", all_of_it, len(bodies))
    after("all bodies shown", all_of_it, len(bodies))
    after("a part hidden", lambda: setattr(part.ViewObject, "Visibility", False))
    after("a part shown", lambda: setattr(part.ViewObject, "Visibility", True))
    after("a part moved", lambda: setattr(part, "Placement", App.Placement(V(70, 5, 0), App.Rotation())), 40)

    def add():
        doc.openTransaction("Box")
        S["new"] = components.new_component(doc, "More")
        box = components.new_body_in(doc, S["new"]).newObject("PartDesign::AdditiveBox", "Box")
        box.Length = 5
        doc.commitTransaction()

    after("a part added", add, 40)
    after("Undo", doc.undo, 40)
    after("Redo", doc.redo, 40)
    after("a joint deleted", lambda: doc.removeObject(S["joints"][1].Name), 40)
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    line = sketch.addGeometry(Part.LineSegment(V(0, 40, 0), V(30, 40, 0)))
    sketch.addConstraint(Sketcher.Constraint("DistanceX", line, 1, line, 2, 30.0))
    sketch.addConstraint(Sketcher.Constraint("Horizontal", line))
    after("a sketch added", lambda: None, 40)
    after("a sketch opened", lambda: Gui.ActiveDocument.setEdit(sketch.Name), 40)
    h.check("E ... with its sizes", sizes["a sketch opened"][vr_scene.LABELS_SHOWN] >= 1, sizes["a sketch opened"])
    after("a size changed", lambda: sketch.setDatum(0, App.Units.Quantity("35 mm")), 40)
    after("a sketch closed", lambda: Gui.ActiveDocument.resetEdit(), 40)
    scene().found = None
    tick()
    h.check("E a picture after all this", scene() is not None)


def f_closed():
    from fission180 import vr_input, vr_scene, vr_view

    paths = shown_origins()
    vr_view.stop()
    vr_view.XR_MODULE = vr_input.TEST = None
    h.check("F VR is closed", not vr_view.running())
    h.check("F nothing of VR's is left in the origins", inside(vr_scene.MARKERS) == 0, inside(vr_scene.MARKERS))
    h.check("F they tell Coin of their changes again", all(p.getTail().isNotifyEnabled() for p in paths))
    S["paths"] = paths
    h.view().redraw()


def desktop_sized():
    from fission180 import handle_look, vr_scene
    from pivy import coin

    view, off = h.view(), []
    action = coin.SoGetMatrixAction(coin.SbViewportRegion(100, 100))
    for path in S["paths"]:
        action.apply(path)
        centre = V(*[float(v) for v in action.getMatrix().getValue()[3][:3]])
        drawn = vr_scene._private_parts(path.getTail(), coin)[1].scaleFactor.getValue().getValue()[0]
        off.append(drawn / (handle_look.mm_per_px(view, centre) * 40.0))
    S["desktop"] = (min(off), max(off))
    return 0.8 < min(off) and max(off) < 1.25


f_closed.done = desktop_sized
f_closed.done_what = "the desktop draws the origins at its own size"

h.run("vr_joint_origins", [build, a_taken, b_drawn, c_laser, d_hidden, e_found, f_closed], paced_by="state")
