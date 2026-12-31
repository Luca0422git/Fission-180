# SPDX-License-Identifier: LGPL-2.1-or-later
"""A joint's origins drawn as one kept list each (fission180/origin_marker.py) look, pick and light up
exactly as FreeCAD's own (Assembly's SoSwitchMarker), which send some 75 calls each for every picture.

The same design with the same view is drawn with both kinds of marker; the pictures of the 3D view must
be the same to the last pixel:
A  as made; near and far; turned; one joint hidden; another colour for an axis; the marker FreeCAD shows
   while a joint is made (its preview).
B  A joint selected, one lit up by the pointer, and both at once beside others that are neither.
C  What a click finds, on a grid of pixels round an origin.
D  The list is used, whatever the view, and never stale: a change the nodes do not tell of is not drawn,
   the same change told is, and after it is taken back the picture is FreeCAD's again.
E  Switched off (OriginLists), a design gets FreeCAD's own markers.
F  Two designs open: they share what their origins draw. The one that made it is closed: the other's are
   as before, near and far. The last one closed: nothing of it is kept.
G  Saved, closed and opened again: the same picture.
"""

import gc
import os
import tempfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide6 import QtCore, QtGui, QtWidgets

from Fission180Tests.gui import harness as h
from Fission180Tests.gui.origin_steps import NAMES, change_to, far_off, kinds

V = App.Vector
S = {}


def build(name="Origins"):
    from fission180 import components, joints

    Gui.activateWorkbench("Fission180Workbench")
    doc = App.newDocument(name)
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
    for one, two in ((0, 1), (1, 2)):
        snap = joints.snap_candidates(picks[two])[0]
        S["joints"].append(joints.create_as_built_joint(doc, "revolute", parts[one], parts[two], picks[two], snap))
    doc.recompute()
    components.set_active(None, doc)
    h.fit()


def made():
    """The markers of the test's joints."""
    return [getattr(joint.ViewObject.Proxy, name) for joint in S["joints"] for name in NAMES]


def picture():
    """The 3D view as it is on the screen, after two frames (the first one may make the lists)."""
    h.view_drawn()
    h.view_drawn()
    widget = h.gl_widget()
    image = QtGui.QGuiApplication.primaryScreen().grabWindow(0).toImage()
    ratio = image.width() / float(QtGui.QGuiApplication.primaryScreen().geometry().width())
    corner = widget.mapToGlobal(QtCore.QPoint(0, 0))
    return image.copy(*(int(n * ratio) for n in (corner.x(), corner.y(), widget.width(), widget.height())))


def same(what):
    """The check of this test: both kinds draw the same picture. Returns it."""
    ours, theirs = kinds()
    mine = picture()
    change_to(S["joints"], theirs)
    wanted = picture()
    change_to(S["joints"], ours)
    again = picture()
    off = far_off(mine, wanted), far_off(again, wanted)
    if any(off):
        mine.save(os.path.join(h.OUT_DIR, "joint-origins-%s-ours.png" % what.replace(" ", "-")))
        wanted.save(os.path.join(h.OUT_DIR, "joint-origins-%s-freecad.png" % what.replace(" ", "-")))
    h.check("%s: the same picture as FreeCAD's markers" % what, off == (0, 0), off)
    return mine


def a_looks():
    ours, _theirs = kinds()
    h.check("A new joints have the kept markers", ours is not None and all(type(one) is ours for one in made()),
            {type(one).__name__ for one in made()})
    for joint in S["joints"]:
        joint.ViewObject.Visibility = False
    bare = picture()
    for joint in S["joints"]:
        joint.ViewObject.Visibility = True
    S["plain"] = same("A as made")
    turned = S["plain"].copy()
    turned.setPixel(3, 3, turned.pixel(3, 3) ^ 0xFF)
    h.check("A (one pixel that is not the same is seen)", far_off(turned, S["plain"]) == 1, far_off(turned, S["plain"]))
    S["plain"].save(os.path.join(h.OUT_DIR, "joint-origins.png"))
    h.check("A ... and the origins are in it", far_off(bare, S["plain"]) > 300, far_off(bare, S["plain"]))
    camera = h.view().getCameraNode()
    was = camera.height.getValue()
    for what, height in (("A near", was / 6), ("A far", was * 5)):
        camera.height.setValue(height)
        same(what)
    camera.height.setValue(was)


def a_more():
    h.view().viewFront()
    h.view_still()
    same("A from the front")
    h.fit()
    S["joints"][0].ViewObject.Visibility = False
    one = same("A one joint hidden")
    S["joints"][0].ViewObject.Visibility = True
    h.check("A ... it is gone", far_off(one, picture()) > 100)
    proxy = S["joints"][0].ViewObject.Proxy
    proxy.showPreviewJCS(True, App.Placement(V(5, 5, 30), App.Rotation(V(1, 0, 0), 30)), S["joints"][0].Reference1)
    with_preview = same("A the preview marker")
    proxy.showPreviewJCS(False)
    h.check("A ... it shows", far_off(with_preview, picture()) > 100)

    class Colour:
        @staticmethod
        def getPropertyByName(_name):
            return (1.0, 0.0, 1.0, 0.0)

    before = picture()
    kept, proxy.switch_JCS1.colours = list(proxy.switch_JCS1.colours), list(proxy.switch_JCS1.colours)
    proxy.onChanged(Colour, "color_X_axis")
    same("A another colour for one axis")
    h.check("A ... it is drawn", far_off(before, picture()) > 10)
    proxy.switch_JCS1.colours = kept
    for name in NAMES:
        getattr(proxy, name).colours = list(kept)
        getattr(proxy, name)._paint()
    h.check("A ... and taken back", far_off(before, picture()) == 0, far_off(before, picture()))


def tip(joint, which="switch_JCS1", along=0.6):
    """A pixel of the 3D view on the Z axis of a joint's origin."""
    from fission180 import handle_look

    marker = getattr(joint.ViewObject.Proxy, which)
    centre = V(*marker.transform.translation.getValue().getValue())
    turn = App.Rotation(*marker.transform.rotation.getValue().getValue())
    return h.screen_point(centre + turn.multVec(V(0, 0, 1)) * (handle_look.mm_per_px(h.view(), centre) * 40 * along))


def lit():
    """What is under the pointer: the names on the way to it (a joint is in the assembly)."""
    seen = Gui.Selection.getPreselection()
    return [seen.ObjectName] + [name for sub in seen.SubElementNames for name in sub.split(".")]


def b_near():
    Gui.Selection.clearSelection()
    S["unlit"] = picture()
    h.move(tip(S["joints"][0]))


b_near.done = lambda: S["joints"][0].Name in lit()
b_near.done_what = "the pointer to light up a joint"


def b_selected():
    seen = Gui.Selection.getPreselection()
    # (as a click in the view says it: the way through the assembly. The joint alone colours nothing, in
    #  FreeCAD's markers neither)
    Gui.Selection.addSelection(App.ActiveDocument.Name, seen.ObjectName, seen.SubElementNames[0])
    h.move(tip(S["joints"][1]))


b_selected.done = lambda: S["joints"][1].Name in lit()
b_selected.done_what = "the pointer to light up the other joint"


def b_lit():
    S["both"] = same("B one selected, one under the pointer")
    h.move(QtCore.QPoint(8, 8))


b_lit.done = lambda: not any(lit())
b_lit.done_what = "nothing under the pointer"


def b_chosen():
    chosen = same("B one selected")
    for what, one, other in (("a selected one shows", chosen, S["unlit"]), ("one under the pointer shows", S["both"], chosen)):
        h.check("B " + what, far_off(one, other) > 30, far_off(one, other))
    Gui.Selection.clearSelection()
    none = same("B none selected again")
    h.check("B ... as before", far_off(none, S["unlit"]) == 0, far_off(none, S["unlit"]))


def found():
    """What a click finds on a grid of pixels round an origin."""
    middle, out = tip(S["joints"][0], along=0.3), []
    widget = h.gl_widget()
    ratio = widget.devicePixelRatioF()
    for dx in range(-48, 49, 6):
        for dy in range(-48, 49, 6):
            x, y = (middle.x() + dx) * ratio, (widget.height() - middle.y() - dy) * ratio
            info = h.view().getObjectInfo((int(x), int(y))) or {}
            out.append((info.get("Object"), info.get("Component"), *(round(info.get(k, 0.0), 3) for k in "xyz")))
    return out


def c_found():
    ours, theirs = kinds()
    picture()
    mine = found()
    change_to(S["joints"], theirs)
    picture()
    wanted = found()
    change_to(S["joints"], ours)
    names = [joint.Name for joint in S["joints"]]
    h.check("C a click finds the same", mine == wanted,
            [pair for pair in zip(mine, wanted) if pair[0] != pair[1]][:5])
    h.check("C ... the origin among it", sum(one[0] in names for one in mine) >= 5, sum(one[0] in names for one in mine))


def d_kept():
    from fission180 import origin_marker

    ours, theirs = kinds()
    camera = h.view().getCameraNode()
    near = camera.height.getValue() * 0.7  # (another size, another place in the picture)
    far = camera.height.getValue()
    change_to(S["joints"], theirs)
    camera.height.setValue(near)
    wanted = picture()
    change_to(S["joints"], ours)
    camera.height.setValue(far)
    look = made()[0].look  # (held: its nodes are used below)
    points = look.node.getChild(look.node.getNumChildren() - 1).getChild(2)  # (Z's: the last one drawn)
    ends = [tuple(points.point[i].getValue()) for i in range(2)]
    h.check("D the origins of one look share what they draw", all(one.look is look for one in made())
            and len({int(one.kept.getChild(0).this) for one in made()}) == 1, len(origin_marker._SHARED))
    picture()  # (the lists are made)
    points.enableNotify(False)
    points.point.setValues(0, [(0, 0, 0), (0, 0, 3)])
    points.enableNotify(True)
    camera.height.setValue(near)
    mine = picture()
    h.check("D what the nodes do not tell of is not drawn: the list is used, at any size",
            far_off(mine, wanted) == 0, far_off(mine, wanted))
    points.touch()
    longer = picture()
    h.check("D told, it is drawn at once", far_off(longer, wanted) > 30, far_off(longer, wanted))
    points.point.setValues(0, ends)
    back = picture()
    h.check("D taken back, the picture is FreeCAD's again", far_off(back, wanted) == 0, far_off(back, wanted))


def e_off():
    from fission180 import joints_ui, origin_marker

    _ours, theirs = kinds()
    group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180")
    group.SetBool("OriginLists", False)
    try:
        h.check("E switched off: said so", not origin_marker.wanted())
        view = App.ActiveDocument.addObject("App::FeaturePython", "Other").ViewObject
        joints_ui.JointView(view)
        h.check("E ... a new joint has FreeCAD's own", type(view.Proxy.switch_JCS1) is theirs,
                type(view.Proxy.switch_JCS1).__name__)
    finally:
        group.RemBool("OriginLists")
    h.check("E and on again", origin_marker.wanted())


def has_markers():
    """A new joint gets its markers a turn after it was computed (joints_ui.Watch)."""
    return all(joint.ViewObject.Proxy is not None for joint in S["joints"])


def f_second():
    S["look"] = made()[0].look
    S["first"], S["node"] = App.ActiveDocument.Name, int(S["look"].node.this)
    build("Second")


f_second.done = has_markers
f_second.done_what = "the new joints' markers"


def f_two():
    from fission180 import origin_marker

    first = S.pop("look")
    h.check("F a second design's origins draw the same nodes", all(one.look is first for one in made())
            and int(made()[0].kept.getChild(0).this) == S["node"], len(origin_marker._SHARED))
    same("F the second design")


def f_one_closed():
    App.closeDocument(S["first"])


f_one_closed.done = lambda: S["first"] not in App.listDocuments() and App.ActiveDocument is not None
f_one_closed.done_what = "the first design to be closed"


def f_other():
    h.check("F the other one closed: what they drew is still there", int(made()[0].kept.getChild(0).this) == S["node"])
    same("F the other one closed")
    camera = h.view().getCameraNode()
    camera.height.setValue(camera.height.getValue() / 3)
    same("F the other one closed, near")
    S.clear()
    App.closeDocument(App.ActiveDocument.Name)


def nothing_kept():
    from fission180 import origin_marker

    gc.collect()
    return not App.listDocuments() and not len(origin_marker._SHARED)


f_other.done = nothing_kept
f_other.done_what = "what the origins drew to be let go of with the last design"


def f_third():
    build("Third")


f_third.done = has_markers
f_third.done_what = "the new joints' markers"


def f_again():
    same("F a design made after all were closed")


def g_turned():
    """The view turned. Its picture is taken in the next step, once the ViewCube has turned with it."""
    h.view().viewFront()
    h.view().getCameraNode().orientation.setValue(0.4, 0.2, 0.1, 0.9)


def cube_follows():
    """The ViewCube in the corner shows the view as it is now. It follows it 25 times a second, not with each picture:
    one taken at once still had the cube of the view before (6305 pixels, now and then)."""
    from fission180 import viewcube, viewcube_ui

    cube = viewcube_ui.cube_of(h.view())
    return cube is not None and cube.camera is not None and viewcube.same_orientation(
        viewcube_ui.orientation_of(h.view()), cube.camera, 1e-9)


g_turned.done = cube_follows
g_turned.done_what = "the ViewCube to turn with the view"


def g_saved():
    from fission180 import commands

    S["told"], real = [], commands.tell

    def tell(msg):
        S["told"].append(msg)
        real(msg)

    commands.tell = tell
    S["camera"] = h.view().getCamera()
    S["as_saved"] = picture()
    path = os.path.join(tempfile.mkdtemp(), "origins.FCStd")
    App.ActiveDocument.saveAs(path)
    App.closeDocument(App.ActiveDocument.Name)
    App.openDocument(path)


def g_open():
    """The design is open again, and the message of its save was said: it comes when the version is stored, by a
    thread, on a busy machine after the opening, and then lay over the view in the picture."""
    doc = App.ActiveDocument
    there = doc is not None and h.view() is not None and doc.FileName.endswith("origins.FCStd")
    return there and any("origins" in msg for msg in S["told"])


g_saved.done = g_open
g_saved.done_what = "the design to be open again and its save to be told"


def g_quiet():
    from fission180 import commands

    commands.hush()  # ("Saved origins (v1)" lies over the view)


g_quiet.done = lambda: not QtWidgets.QToolTip.isVisible()
g_quiet.done_what = "the message of the save to be gone"


def g_opened():
    from fission180 import joints

    S["joints"] = [obj for obj in App.ActiveDocument.Objects if joints.is_joint(obj)]
    h.check("G opened again: its joints have the kept markers", len(S["joints"]) == 2
            and all(type(one) is kinds()[0] for one in made()), len(S["joints"]))
    h.view().setCamera(S["camera"])
    h.wait_for(cube_follows, "the ViewCube to turn with the view of the design opened again")
    opened = same("G opened again")
    h.check("G ... it looks as it was saved", far_off(opened, S["as_saved"]) == 0, far_off(opened, S["as_saved"]))
    if far_off(opened, S["as_saved"]):
        opened.save(os.path.join(h.OUT_DIR, "origins-opened.png"))
        S["as_saved"].save(os.path.join(h.OUT_DIR, "origins-saved.png"))


build.done = has_markers
build.done_what = "the joints' markers"

h.run("joint_origins", [build, a_looks, a_more, b_near, b_selected, b_lit, b_chosen, c_found, d_kept, e_off, f_second,
                        f_two, f_one_closed, f_other, f_third, f_again, g_turned, g_saved, g_quiet, g_opened],
      paced_by="state")
