# SPDX-License-Identifier: LGPL-2.1-or-later
"""VR's panels, X panel, pop-ups and number pad (plan 2026-12-11-vr-port.md, Task 4), without a
headset: a pretend VR frame (pivy nodes for the room, a vr_input Frame built with frame_dict /
hand_dict, a laser aimed by the test) drives the real panels and keypad layers in the real
Fission window, and the checks look at the real Qt widgets.

Proves: a panel under the laser gets hover / press / release at the right pixels and claims the
laser; its picture is upright (drawn in the 3D view); the nearest panel wins; a press that starts on a panel is released there (and one that
starts in the 3D scene never ends on a panel); a mirrored QPushButton and QCheckBox on the left
controller are clicked through; the X panel opens with open_panel "x" on the left controller
and a click on a browser row selects it, one on its arrow opens it; a QMessageBox and a QMenu
shown while VR runs become panels and a click on them answers / chooses; a trigger press in the 3D
scene while a menu is open closes the menu and goes no further; a text question gets
the typing note; a command's task panel (Fillet) is a panel whose Cancel works; the number pad
comes for a focused number field and a Fission value box (a name field gets VR's text keyboard,
vr_keyboard, not the pad: one way to type words, the merge of the VR round 4), and 1 2 . 5
Enter types 12.5 and Enter; it comes for Extrude's arrow box (2 5 Enter is 25 mm) and a sketch
tool's length box (3 0 Enter draws a 30 mm line), the keys going the way typing on the 3D view
goes; closing VR mid-press leaves no button held and puts the file dialog setting back; and a VR
session that crashed (this run's starting settings: Fission180Tests/fixtures/vr_panels.user.cfg)
gets that setting back when Fission starts, not only at the next VR start.

Home and double-clicks (Luca, 2026-12-14: "There's no home screen ... I can't create a new sketch or
select a current one"): two trigger pulls on a list row are a double-click by the VR frame's clock,
also when the laser jerked onto the next row (it lands on the first); with VR's Shift held (the
left trigger) a pull's press and release carry Shift; the Home tab in front: the
Home page is a screen 1 m straight ahead, in the room, facing the eyes, readable, its picture the
desktop's, still when the head turns; its search box clicked: VR's text keyboard comes for it
(no typing note, vr_home.NOTE_TEXT, over it), Enter on it: it steps aside; the design's tab in
front: it goes.

Round 2 (Luca's first modelling test, 2026-12-12: "I want all the dialog boxes and options to be
anchored to the left controller ... I don't want it to follow my gaze"; the number pad "in between
the controller and the selection wheel"; the sketch pad "entirely broken"): every dialog, message,
pop-up menu and list sits on the left side of the LEFT controller, static to it (the head turned:
nothing moves), several side by side without overlapping, a tall one at most DIALOG_MAX_H tall; a
combo box's list sits on its dialog; the number pad sits on the left controller inside the Y
palette's ring, static, its operations always shown, "−" first a negative number (Extrude −5
Enter cuts 5 mm into the box), Enter, Next (Tab: the next field). FreeCAD's 2-Point Rectangle with
the real VR pointer: a click, 1 2 5 typed is 125 (it was 5: the pad went for a frame when FreeCAD
moved the keyboard to the 3D view, and started afresh), back to 40, Next, 2 5, Enter: a 40 x 25
rectangle where the laser pointed, and the 3D view got no pointer move while the laser was on the
pad (the shape stays put); the same with another program in front (Fission not the active
window: FreeCAD's box selected its number again after each key). What the pad typed never
comes back (review, 2026-12-12): 1 2 typed without Enter, then a button pressed (the field
changed meanwhile or not), a label pressed, or the field away until the pad went: back on the
field, 5 is 5, not 125; and with the widget its keys go to gone, a key goes nowhere, not into the
name field that has the keyboard.

The VR audit (2026-12-14, items 1, 5, 6: "you can't type a sketch dimension", "you can't type
words", "Change Parameters can't be edited"; the round 4 typed words on an ABC page of the pad,
merged into VR's text keyboard, merge/vr-round4): renaming the body in the browser brings VR's
keyboard (below the left controller, keys of 10 mm or more), ⇧ b r a c k e t Enter names it
Bracket; Change Parameters' Expression cell gets the number pad, 5 0 Enter sets width to 50 mm,
and "= abc" (the pad hands the cell to VR's keyboard) w i d t h ?123 / 2 Enter makes half =
width/2 (25 mm); Sketch Dimension on a 40 mm line: the pad comes for its value box (not the
keyboard), 2 5 Enter makes the line 25 mm. A password box (review, round 4): the keyboard's line
shows its dots, never the key. Pictures of the pad and a dialog in place:
vr_panels-left-hand.png, vr_panels-sketch-pad.png, vr_panels-keyboard.png in the test output
folder."""
import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin

from Fission180Tests.gui import harness as h
from PySide import QtCore, QtGui, QtWidgets

import math
import os

s = {"time": 100.0}
HEAD = (0.0, 1.6, 0.0, 0.0, 0.0, 0.0, 1.0)  # looking along -Z
TURNED_HEAD = (0.1, 1.55, 0.05, 0.0, 0.3826834, 0.0, 0.9238795)  # moved, looking 45 degrees left
LEFT_GRIP = (-0.25, 1.15, -0.35, -0.258819, 0.0, 0.0, 0.965926)  # tilted 30 degrees
RIGHT_GRIP = (0.2, 1.1, -0.3, 0.0, 0.0, 0.0, 1.0)
NO_TURN = (0.0, 0.0, 0.0, 1.0)
DIALOG_PARAMS = "User parameter:BaseApp/Preferences/Dialog"


def near(a, b, tol=0.6):
    return abs(a - b) <= tol


class Laser:
    def __init__(self):
        self.set(None)

    def set(self, ray):
        self.origin, self.direction = ray if ray is not None else (None, None)
        self.distance = 3.0
        self.claimed = None

    def claim(self, name, distance):
        self.claimed = name
        self.distance = distance


class Room:
    def __init__(self):
        self.root = coin.SoSeparator()
        self.overlay = coin.SoSeparator()
        self.left = coin.SoSeparator()
        self.right = coin.SoSeparator()
        for node in (self.overlay, self.left, self.right):
            self.root.addChild(node)


class Ctx:
    """What vr_view's Context gives a layer (contract C4), pretended."""

    def __init__(self):
        from fission180 import vr_math

        self.room = Room()
        self.laser = Laser()
        self.open_panel = None
        self.view = None
        self.world = vr_math.World()
        self.frame = None
        self.buzzes = []
        self.slots = []  # (vr_view's: the layers by name; the pad finds VR's keyboard here)

    def haptic(self, hand, seconds, amplitude):
        self.buzzes.append((hand, seconds, amplitude))


def tick(ray=None, trigger=0.0, a=False, b=False, stick=(0.0, 0.0), dt=0.05, pointer=None, head=HEAD):
    """One VR frame: the controllers as given (a, b: the right controller's A, B), the laser along
    ray, the panels, number pad and keyboard layers updated in vr_view's order (and a pointer
    layer after them, when given), then the events they posted delivered."""
    from fission180 import vr_input

    ctx = s["ctx"]
    s["time"] += dt
    right = vr_input.hand_dict(grip=RIGHT_GRIP, aim=RIGHT_GRIP, trigger=trigger, primary=a, secondary=b, stick=stick)
    left = vr_input.hand_dict(grip=LEFT_GRIP)
    ctx.frame = vr_input.read(vr_input.frame_dict(s["time"], head=head, left=left, right=right), ctx.frame)
    ctx.laser.set(ray)
    s["panels"].update(ctx)
    s["keypad"].update(ctx)
    s["keyboard"].update(ctx)
    if pointer is not None:
        pointer.update(ctx)
    QtWidgets.QApplication.processEvents()


def aim(panel, x, y):
    from fission180 import vr_panels, vr_panels_core

    pose = vr_panels.room_pose(panel, s["ctx"])
    return vr_panels_core.aim_ray(pose, panel.width_m, panel.height_m, x / float(panel.w_px), y / float(panel.h_px))


def aim_widget(panel, widget, point=None):
    """The laser at a point of a widget shown on a mirror panel (its middle by default)."""
    point = point if point is not None else widget.rect().center()
    x, y = panel.panel_pixel(widget.mapTo(panel.widget, point))
    return aim(panel, x, y)


def click(ray, button="left"):
    tick(ray)
    tick(ray, trigger=1.0 if button == "left" else 0.0, a=button == "right")
    tick(ray)
    # a click on a window that is not active yet waits for it (MirrorPanel._activate), looked at in
    # each VR frame: VR's frames never stop, so go on with them (a busy machine: the click never came)
    from fission180 import vr_panels

    def waits():
        return any(getattr(panel, "_holding", None) is not None for panel in vr_panels.live())

    if waits():
        h.wait_for(lambda: tick(ray) or not waits(), "the clicked window is active, the click handed over")


def hover(panel, widget, point, frames=8):
    """The laser held on a spot for a few frames (shaking a little, as a hand does)."""
    for i in range(frames):
        x, y = panel.panel_pixel(widget.mapTo(panel.widget, point + QtCore.QPoint(i % 2, 0)))
        tick(aim(panel, x, y))


def recorder(panel):
    seen = []
    panel.on_hover = lambda x, y: seen.append(("hover", x, y))
    panel.on_press = lambda b, x, y: seen.append(("press", b, x, y))
    panel.on_release = lambda b, x, y: seen.append(("release", b, x, y))
    panel.on_leave = lambda: seen.append(("leave",))
    panel.on_wheel = lambda steps: seen.append(("wheel", steps))
    return seen


def in_plane(panel, x=0.0, y=0.0):
    """A point of a panel on the left controller (its own metres from its middle) in the Y
    palette's plane there: x to the controller's right, y up the plane, z towards the eyes."""
    from fission180 import vr_math as vm
    from fission180 import vr_panels

    frame = vr_panels.hand_frame()
    return vm.pose_apply(vm.pose_inverse(frame), vm.pose_apply(panel.pose, (x, y, 0.0)))


def left_side(panel):
    """On the left controller, on its left side (its right edge LEFT_GAP left of it)."""
    from fission180 import vr_panels_core

    right_edge = in_plane(panel, panel.width_m / 2.0)[0]
    return panel.parent == s["ctx"].room.left and right_edge <= -vr_panels_core.LEFT_GAP + 1e-6


def stays_put(panels, what):
    """The head moves and turns: nothing on the left controller moves or turns with it."""
    before = [p.pose for p in panels]
    for _ in range(3):
        tick(head=TURNED_HEAD)
    after = [p.pose for p in panels]
    tick()
    h.check("%s: static to the controller (the head turned 45 degrees, it did not move)" % what,
            before == after, (before, after))


def last(seen, kind):
    found = [e for e in seen if e[0] == kind]
    return found[-1] if found else None


# -- steps -----------------------------------------------------------------------------------------


def setup():
    import types

    from fission180 import commands, extrude, sketch_ui, vr_keyboard, vr_keypad, vr_panels

    # This run starts with what a VR session that crashed leaves (Fission180Tests/fixtures/
    # vr_panels.user.cfg): Qt's own file dialogs still forced, the user's own choice (none) kept
    h.check("Fission's start gave back the file dialog setting a crashed VR session left",
            "DontUseNativeDialog" not in (App.ParamGet(DIALOG_PARAMS).GetBools() or []),
            App.ParamGet(DIALOG_PARAMS).GetBools())
    h.check("...and keeps nothing for a later start", not App.ParamGet(vr_panels.KEEP_PARAMS).GetBool("DialogKept", False))
    Gui.activateWorkbench("Fission180Workbench")
    App.newDocument("VRPanels")
    body = s["body"] = commands.ensure_body()
    planes = sketch_ui.origin_planes(body)
    sketch = sketch_ui.create_sketch(body, (planes["XY_Plane"], ""))
    h.draw_rectangle(sketch, 0, 0, 40, 30)
    extrude.make(body, sketch, {"distance": 10.0})
    App.ActiveDocument.recompute()
    h.fit()
    App.ParamGet(DIALOG_PARAMS).SetBool("DontUseNativeDialog", False)  # (the user's own choice)
    s["qt_attribute"] = QtWidgets.QApplication.testAttribute(QtCore.Qt.AA_DontUseNativeDialogs)
    s["ctx"] = Ctx()
    s["panels"] = vr_panels.layer(s["ctx"])
    s["keypad"] = vr_keypad.layer(s["ctx"])
    s["keyboard"] = vr_keyboard.layer(s["ctx"])
    s["ctx"].slots = [types.SimpleNamespace(name=layer.name, layer=layer, on=True)
                      for layer in (s["panels"], s["keypad"], s["keyboard"])]
    h.check("the panels layer is named panels", s["panels"].name == "panels")
    h.check("the keypad layer is named keypad", s["keypad"].name == "keypad")
    h.check("VR's text keyboard layer is named keyboard (on a PC too since the VR round 4 merge)",
            s["keyboard"].name == "keyboard")
    h.check("while VR runs FreeCAD's file dialogs are Qt's own",
            App.ParamGet(DIALOG_PARAMS).GetBool("DontUseNativeDialog", False))
    h.check("...and Fission's own file dialogs too",
            QtWidgets.QApplication.testAttribute(QtCore.Qt.AA_DontUseNativeDialogs))
    tick()
    tick()
    shown = s["panels"].windows.popups.shown.values()
    h.check("no window of Fission's own is shown in VR while nothing pops up", not shown,
            [(i.kind, i.widget.metaObject().className(), i.widget.windowTitle()) for i in shown])


def plain_panel():
    from fission180 import vr_panels

    ctx = s["ctx"]
    a = s["a"] = vr_panels.Panel("test A", 0.2, 0.1, ctx.room.overlay)
    a.set_pose(((0.0, 1.5, -0.6), NO_TURN))
    h.check("a panel paints", a.paint(lambda p, w, h_: p.fillRect(0, 0, w, h_, QtGui.QColor("orange"))))
    h.check("its pixels: 1600 per metre", (a.w_px, a.h_px) == (320, 160), (a.w_px, a.h_px))
    seen = s["seen_a"] = recorder(a)
    ray = aim(a, 80, 40)
    tick(ray)
    spot = last(seen, "hover")
    h.check("the laser on it: a hover at the right pixel",
            spot is not None and near(spot[1], 80) and near(spot[2], 40), seen)
    h.check("it claims the laser, which ends on it",
            ctx.laser.claimed == "panels" and abs(ctx.laser.distance - 0.4) < 1e-3,
            (ctx.laser.claimed, ctx.laser.distance))
    tick(ray, trigger=1.0)
    press = last(seen, "press")
    h.check("the right trigger presses the left button there",
            press is not None and press[1] == "left" and near(press[2], 80) and near(press[3], 40), seen)
    h.check("a small buzz on the press", ctx.buzzes and ctx.buzzes[-1][0] == 1, ctx.buzzes)
    tick(ray)
    release = last(seen, "release")
    h.check("...and lets it go there", release is not None and release[1] == "left" and near(release[2], 80), seen)
    tick(ray, a=True)
    tick(ray)
    h.check("A is the right button (Luca, 2026-12-13)",
            last(seen, "press")[1] == "right" and last(seen, "release")[1] == "right", seen[-4:])
    presses = len([e for e in seen if e[0] in ("press", "release")])
    tick(ray, b=True)
    tick(ray)
    h.check("B is no button", len([e for e in seen if e[0] in ("press", "release")]) == presses, seen[-4:])
    tick(ray, stick=(0.0, 0.9))
    h.check("the right thumbstick pushed up: one wheel step up", last(seen, "wheel") == ("wheel", 1), seen[-3:])
    tick(ray, stick=(0.0, 0.0))
    tick(None)
    h.check("the laser off it: a leave", seen[-1] == ("leave",), seen[-3:])
    h.check("and the laser is not claimed", ctx.laser.claimed is None, ctx.laser.claimed)


def panel_in_tiles():
    """A big picture that changes in places (tile_px, the palette with a long list open): cut into tiles that
    show, put together, exactly the picture; a change in one place sends only the tiles it touches."""
    from fission180 import vr_panels

    sent = {}
    send = vr_panels.Panel._send

    def kept(panel, tile, image, fill):
        sent[tile] = (image.copy(), fill)
        return send(panel, tile, image, fill)

    def seen(panel):
        """What the tiles show together (the part of each texture that its face takes)."""
        whole = QtGui.QImage(panel.w_px, panel.h_px, QtGui.QImage.Format_ARGB32_Premultiplied)
        whole.fill(QtCore.Qt.transparent)
        p = QtGui.QPainter(whole)
        p.setCompositionMode(QtGui.QPainter.CompositionMode_Source)
        for tile in panel._tiles:
            image = pictures[tile][0]
            s0, t0, s1, t1 = tile.fill
            corners = [tuple(point.getValue()) for point in tile.coords.point.getValues(0)]
            left = (corners[0][0] / panel.width_m + 0.5) * panel.w_px
            top = (0.5 - corners[2][1] / panel.height_m) * panel.h_px
            w, h_ = image.width(), image.height()
            p.drawImage(QtCore.QPoint(round(left), round(top)), image,
                        QtCore.QRect(round(s0 * w), round((1.0 - t1) * h_), round((s1 - s0) * w), round((t1 - t0) * h_)))
        p.end()
        return whole

    def draw(p, w, h_):
        for k in range(12):
            p.setBrush(QtGui.QColor.fromHsv(k * 30, 200, 230, 180))
            p.drawEllipse(QtCore.QPointF(w * (k % 3 + 0.5) / 3.0, h_ * (k // 3 + 0.5) / 4.0), 70, 60 + spot[0] * (k == 4))

    spot, pictures = [0], {}
    vr_panels.Panel._send = kept
    try:
        panel = vr_panels.Panel("tiles", 0.35, 0.45, s["ctx"].room.overlay, tile_px=200)
        h.check("a picture in tiles", len(panel._tiles) > 4 and panel.paint(draw), len(panel._tiles))
        pictures.update(sent)
        h.check("the tiles together are the picture", seen(panel) == panel.image)
        sent.clear()
        spot[0] = 15
        w, h_ = panel.size_px
        place = QtCore.QRectF(w / 2.0 - 75, h_ * 3 / 8.0 - 80, 150, 160)
        h.check("painted again in one place", panel.paint(draw, only=[place]))
        h.check("...only the tiles there are sent again", 0 < len(sent) < len(panel._tiles), len(sent))
        pictures.update(sent)
        again = panel.image.copy()
        h.check("...and together they are the new picture", seen(panel) == again)
        panel.paint(draw)
        h.check("...which is the one painted in one go", again == panel.image)
    finally:
        vr_panels.Panel._send = send
    h.check("the laser finds what is solid in it", panel.takes_laser(1 / 6.0, 1 / 8.0) and not panel.takes_laser(0.001, 0.001))
    panel.destroy()


def lit_keys(layer, labels, what):
    """The laser over keys of the number pad or the keyboard: only the keys it leaves and comes to are painted
    again, and the picture is the one painted in one go."""
    for label in labels:
        layer._hover(*layer.key_pixel(label))
    was = layer.panel.image.copy()
    layer._painted = None
    layer._paint()
    h.check("%s: the lit keys painted alone are the picture painted in one go" % what, was == layer.panel.image)
    layer._leave()
    layer._paint()


def picture_upright():
    """The panel's picture is the right way up and not mirrored (Qt's rows go down, OpenGL's go
    up): a panel of four colours put in the 3D view's own scene, seen from the top."""
    from fission180 import vr_panels
    from Fission180Tests.gui import sketch_input as si

    view = Gui.ActiveDocument.ActiveView
    holder = s["holder"] = coin.SoSeparator()
    view.getSceneGraph().addChild(holder)
    panel = s["quadrants"] = vr_panels.Panel("quadrants", 200.0, 100.0, holder, px_per_m=3.0)  # (mm here)
    panel.set_pose(((0.0, 0.0, 50.0), NO_TURN))

    def draw(p, w, h_):
        for x, y, colour in ((0, 0, "#ff0000"), (1, 0, "#00ff00"), (0, 1, "#0000ff"), (1, 1, "#ffffff")):
            p.fillRect(x * w // 2, y * h_ // 2, w // 2 + 1, h_ // 2 + 1, QtGui.QColor(colour))

    h.check("a 600 x 300 picture", panel.paint(draw) and (panel.w_px, panel.h_px) == (600, 300))
    view.viewTop()  # (x to the right, y up)
    h.fit(iso=False)
    h.view_drawn("the 3D view to draw the panel")
    V = App.Vector
    for x, y, colour, where in ((-50, 25, "#ff0000", "top left"), (50, 25, "#00ff00", "top right"),
                                (-50, -25, "#0000ff", "bottom left"), (50, -25, "#ffffff", "bottom right")):
        seen = si.screen_colours(V(x, y, 50), radius=1)
        h.check("the picture's %s is at the panel's %s" % (colour, where), si.colour_near(colour, seen, 30), seen)
    # What you see is what you click (review I1): a panel is drawn in VR's front depth band, so
    # one behind the design is drawn over it, as the laser takes it. (Only the eyes' perspective
    # puts the design past the band; the real VR module's picture is checked by xr_check:
    # vr_app_steps' b_panel_over.)
    from fission180 import vr_room_core

    band = panel.node.getChild(0).getChild(0).getChild(0)
    h.check("a panel is drawn in front of the design (VR's front depth band)",
            band.isOfType(coin.SoDepthBuffer.getClassTypeId())
            and tuple(band.range.getValue().getValue()) == vr_room_core.UI_DEPTH,
            band.getTypeId().getName().getString())
    panel.destroy()
    view.getSceneGraph().removeChild(holder)
    h.fit()


def nearest_wins():
    from fission180 import vr_panels

    ctx = s["ctx"]
    b = s["b"] = vr_panels.Panel("test B", 0.2, 0.1, ctx.room.overlay)
    b.set_pose(((0.05, 1.5, -0.5), NO_TURN))
    seen_a, seen_b = s["seen_a"], recorder(b)
    del seen_a[:]
    ray = ((0.0, 1.5, -0.2), (0.0, 0.0, -1.0))  # through both
    tick(ray)
    h.check("the nearer panel gets the laser", last(seen_b, "hover") is not None and not seen_a, (seen_a, seen_b))
    h.check("...and the laser ends on it", abs(ctx.laser.distance - 0.3) < 1e-3, ctx.laser.distance)
    b.set_pose(((0.05, 1.5, -0.7), NO_TURN))
    tick(ray)
    h.check("moved behind: the other one wins", last(seen_a, "hover") is not None and seen_b[-1] == ("leave",),
            (seen_a, seen_b))
    b.set_pose(((0.05, 1.5, -0.5), NO_TURN))
    b.visible = False
    tick(ray)
    h.check("a hidden panel is never hit", ("leave",) not in seen_a, seen_a)
    b.destroy()
    b.destroy()  # (twice is fine)
    h.check("a destroyed panel leaves the room", ctx.room.overlay.findChild(b.node) < 0)
    tick(None)


def press_stays():
    """Review focus 1."""
    ctx = s["ctx"]
    a, seen = s["a"], s["seen_a"]
    del seen[:]
    on_a = aim(a, 160, 80)
    off = ((0.5, 1.5, -0.2), (0.0, 0.0, -1.0))  # beside it: no panel
    tick(on_a)
    tick(on_a, trigger=1.0)
    tick(off, trigger=1.0)
    moved = last(seen, "hover")
    h.check("a held press follows the laser off the panel (pixels past its edge)",
            moved is not None and moved[1] > a.w_px, seen[-2:])
    h.check("...and keeps the laser from the 3D scene", ctx.laser.claimed == "panels", ctx.laser.claimed)
    tick(off)
    release = last(seen, "release")
    h.check("let go off the panel: released on the panel it was pressed on",
            release is not None and release[2] > a.w_px, seen[-2:])
    h.check("the release frame is still the panel's", ctx.laser.claimed == "panels", ctx.laser.claimed)
    tick(off)
    h.check("then the laser is free again", seen[-1] == ("leave",) and ctx.laser.claimed is None,
            (seen[-2:], ctx.laser.claimed))
    del seen[:]
    tick(off, trigger=1.0)
    tick(on_a, trigger=1.0)
    h.check("a press that began in the 3D scene: the panel neither claims nor hears it",
            not seen and ctx.laser.claimed is None, (seen, ctx.laser.claimed))
    tick(on_a)
    h.check("...nor gets its release", not any(e[0] == "release" for e in seen), seen)
    tick(on_a)
    h.check("then it hovers again", last(seen, "hover") is not None, seen)
    a.destroy()
    tick(None)


def mirror_buttons():
    from fission180 import vr_math, vr_panels

    ctx = s["ctx"]
    window = s["buttons"] = QtWidgets.QWidget()
    window.setProperty("fission180_vr_skip", True)  # (not shown as a pop-up: mirrored by hand here)
    window.setWindowTitle("VR buttons")
    layout = QtWidgets.QVBoxLayout(window)
    button = s["button"] = QtWidgets.QPushButton("Press me")
    box = s["box"] = QtWidgets.QCheckBox("Tick me")
    layout.addWidget(button)
    layout.addWidget(box)
    s["clicks"] = []
    button.clicked.connect(lambda *_: s["clicks"].append(1))
    window.resize(300, 120)
    window.show()
    h.wait_for(lambda: window.isVisible() and button.width() > 10, "the test buttons are shown")
    mirror = s["mirror"] = vr_panels.MirrorPanel("buttons", window, 0.3, ctx.room.left)
    mirror.set_pose(((0.05, 0.12, -0.05), vr_math.axis_angle((0, 1, 0), 0.4)))
    h.check("a mirror panel keeps the widget's shape", abs(mirror.height_m - 0.3 * 120 / 300.0) < 1e-6,
            mirror.height_m)
    h.check("the widget is not re-parented", window.parentWidget() is None and window.isVisible())
    click(aim_widget(mirror, button))
    h.wait_for(lambda: s["clicks"] == [1], "a click on the mirrored button (on the left controller) clicks it")
    click(aim_widget(mirror, box, QtCore.QPoint(10, box.height() // 2)))  # (on its tick mark)
    h.wait_for(lambda: box.isChecked(), "a click on the mirrored check box ticks it")
    mirror.visible = False  # (out of the way of the X panel and the pad until close_vr)
    tick(None)


def old_picture():
    """A window whose content changed after its last picture (a dialog closed, the next one in its
    place; a slow machine makes few pictures): a press on the old picture never clicks what the
    person has not seen yet. It brings the new picture, and the next click works as always."""
    from fission180 import vr_panels

    window = s["swap"] = QtWidgets.QWidget()
    window.setProperty("fission180_vr_skip", True)
    layout = QtWidgets.QVBoxLayout(window)
    layout.setContentsMargins(0, 0, 0, 0)
    clicks = []
    buttons = []
    for name in ("first", "second", "third"):
        button = QtWidgets.QPushButton(name)
        button.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        button.clicked.connect(lambda *_, name=name: clicks.append(name))
        button.setVisible(name == "first")
        layout.addWidget(button)
        buttons.append(button)
    window.resize(300, 120)
    window.show()
    h.wait_for(lambda: buttons[0].width() > 100, "the first button is shown")
    mirror = vr_panels.MirrorPanel("swap", window, 0.3, s["ctx"].room.left)
    mirror.set_pose(((0.05, 0.12, -0.05), (0.0, 0.0, 0.0, 1.0)))
    click(aim_widget(mirror, buttons[0]))
    h.wait_for(lambda: clicks == ["first"], "a click on the picture clicks the button it shows")
    for old, new, size, what in ((0, 1, None, "in the same place"), (1, 2, (300, 200), "and the window grew")):
        tick(None, dt=20.0)
        ray = aim_widget(mirror, buttons[old])
        mirror._every = 10.0  # (a machine that needs long for a picture: the next one is not due yet)
        buttons[old].hide()
        buttons[new].show()
        if size:
            window.resize(*size)
        h.wait_for(lambda: buttons[new].isVisible() and buttons[new].width() > 100, "the next button is shown")
        del clicks[:]
        click(ray)
        h.settle()
        h.check("a press on the old picture does not click the new button (%s)" % what, clicks == [], clicks)
        h.check("... the new picture is there at once", mirror.digest == mirror.desktop_digest())
        tick(None, dt=1.0)
        click(aim_widget(mirror, buttons[new]))
        h.wait_for(lambda: clicks == [buttons[new].text()], "... and the next click clicks it (%s)" % what)
    mirror.destroy()
    window.close()


def changed_dialog():
    """The other half of old_picture: a dialog that changed since its last picture (a value typed a
    moment ago made it taller), the pressed button still there. What the person sees and presses is
    what is clicked, also when it moved meanwhile (Extrude's OK did nothing, now and then, for the
    shaking hand of the Quest check: 2026-12-23)."""
    from fission180 import vr_panels

    dialog = s["grows"] = QtWidgets.QDialog(Gui.getMainWindow())
    dialog.setProperty("fission180_vr_skip", True)
    layout = QtWidgets.QVBoxLayout(dialog)
    clicks = []
    parts = {}
    for name in ("top", "more", "bottom", "last"):
        widget = parts[name] = QtWidgets.QLabel("more\n" * 6) if name == "more" else QtWidgets.QPushButton(name)
        if name != "more":
            widget.setAutoDefault(False)
            widget.clicked.connect(lambda *_, name=name: clicks.append(name))
        layout.addWidget(widget)
    more = parts["more"]
    more.hide()
    dialog.show()
    dialog.adjustSize()
    h.wait_for(lambda: parts["top"].isVisible() and parts["top"].width() > 10, "the dialog is shown")
    mirror = vr_panels.MirrorPanel("grows", dialog, 0.3, s["ctx"].room.left)
    mirror.set_pose(((0.05, 0.12, -0.05), (0.0, 0.0, 0.0, 1.0)))

    def change(on):
        was = dialog.height()
        more.setVisible(on)
        layout.activate()
        dialog.adjustSize()
        h.wait_for(lambda: dialog.height() != was, "the dialog changed its height")

    def fresh(on):
        """The picture is the dialog's; the next one is not due for a while."""
        if more.isVisible() != on:
            change(on)
        mirror._every = 0.0
        tick(None, dt=20.0)
        h.wait_for(lambda: tick(None, dt=1.0) or mirror.digest == mirror.desktop_digest(), "the picture is up to date")
        mirror._every = 100.0
        del clicks[:]
        s["ctx"].buzzes.clear()

    for start in (False, True):
        for name in ("top", "bottom", "last"):
            what = "%s, the dialog %s" % (name, "shorter" if start else "taller")
            fresh(start)
            ray = aim_widget(mirror, parts[name])
            tick(ray)
            change(not start)
            tick(ray, trigger=1.0)
            tick(ray)
            h.settle()
            h.check("changed just before the press: what was seen is clicked (%s)" % what, clicks == [name],
                    (clicks, vr_panels.last_presses()[-2:]))
            fresh(start)
            ray = aim_widget(mirror, parts[name])
            tick(ray)
            tick(ray, trigger=1.0)
            mirror._every = 0.0  # (the new picture comes while the trigger is held)
            change(not start)
            tick(ray, trigger=1.0, dt=1.0)
            tick(ray, trigger=1.0)
            tick(ray)
            h.settle()
            h.check("changed during the press: still clicked (%s)" % what, clicks == [name],
                    (clicks, vr_panels.last_presses()[-2:]))
            h.wait_for(lambda: tick(None, dt=1.0) or mirror.digest == mirror.desktop_digest(),
                       "... then the panel shows all of the dialog")
    # the laser taken off the button before the trigger opens: no click, as with a mouse
    fresh(False)
    ray = aim_widget(mirror, parts["bottom"])
    tick(ray)
    change(True)
    tick(ray, trigger=1.0)
    tick(aim(mirror, 2, 2), trigger=1.0)
    tick(aim(mirror, 2, 2))
    h.settle()
    h.check("let go beside the button: not clicked", clicks == [], clicks)
    # the button gone: nothing is clicked, and the person is told
    fresh(False)
    ray = aim_widget(mirror, parts["bottom"])
    tick(ray)
    parts["bottom"].hide()
    change(True)
    tick(ray, trigger=1.0)
    felt = list(s["ctx"].buzzes)
    tick(ray)
    h.settle()
    h.check("the pressed button is gone: nothing is clicked", clicks == [], clicks)
    h.check("... and it does not feel like a click", felt == [(1,) + vr_panels.REFUSED_BUZZ], felt)
    mirror.destroy()
    dialog.close()


def timeline_without_padding(x):
    """Luca, 2026-12-31 (on the Quest): "the timeline is unnecessarily big. Like there's a ton of padding around it":
    there the bar was stretched, and the panel showed all of it."""
    from fission180 import timeline_ui

    line = timeline_ui.widget()
    was = line.minimumHeight()
    try:
        line.setMinimumHeight(190)
        h.wait_for(lambda: tick() or (line.height() >= 190 and x.timeline.region_size()[1] < 190),
                   "the stretched timeline's picture is made")
        width, height = x.timeline.region_size()
        row = line._scroll.height()
        h.check("a stretched timeline bar: the panel shows its row of steps, not the empty rest",
                row <= height <= row + 12, (height, row, line.height()))
        h.check("... about 2 cm tall in VR", x.timeline.height_m <= 0.03, x.timeline.height_m)
        for name in ("Fission180Timeline_start", "Fission180Timeline_settings"):
            button = line.findChild(QtWidgets.QToolButton, name)
            middle = button.mapTo(line, button.rect().center())
            seen = x.timeline.global_rect()
            if name.endswith("start"):  # (the settings button is left out beside a short history)
                h.check("... with its buttons whole", seen.contains(button.mapToGlobal(button.rect().topLeft()))
                        and seen.contains(button.mapToGlobal(button.rect().bottomRight())), seen)
            back = x.timeline.widget_point(*x.timeline.panel_pixel(middle))
            h.check("... and the laser still lands where it points", (back - middle).manhattanLength() <= 1,
                    (back, middle))
    finally:
        line.setMinimumHeight(was)
    h.wait_for(lambda: tick() or line.height() < 190, "the timeline as tall as before")


def x_panel_opens():
    from fission180 import browser_ui

    ctx = s["ctx"]
    tree = browser_ui.widget()
    h.check("the browser is there", tree is not None and tree.isVisible())
    ctx.open_panel = "x"
    tick()
    x = s["panels"].windows.x
    h.check("open_panel x opens the X panel", x.is_open() and x.browser is not None,
            (x.is_open(), x.browser, x.timeline))
    if x.browser is None:
        return
    h.check("on the left controller", x.browser.parent == ctx.room.left)
    h.check("at most 40 cm wide", x.timeline is None or x.timeline.width_m <= 0.4 + 1e-9,
            x.timeline and x.timeline.width_m)
    h.check("the browser at 2000 px a metre (readable)", abs(x.browser.px_per_m - 2000.0) < 1.0 or
            x.browser.height_m >= 0.339, (x.browser.px_per_m, x.browser.height_m))
    if x.timeline is not None:
        h.check("the timeline across the top of the L, the browser under it",
                in_plane(x.timeline)[1] > in_plane(x.browser)[1],  # (up the palette's plane)
                (in_plane(x.timeline), in_plane(x.browser)))
        timeline_without_padding(x)
    else:
        h.note("vr", "no timeline shown in this design (hidden): the X panel holds the browser only")
    from fission180 import vr_panels

    h.wait_for(lambda: tick() or not any(p.wants_grab() for p in x.panels()), "the X panel's pictures are made")
    h.settle()
    tick()  # (a repaint the first pictures set going)
    grabs = []
    for _ in range(10):
        before = vr_panels.STATE["grabs"]
        tick()
        grabs.append(vr_panels.STATE["grabs"] - before)
    h.check("while nothing changes, no picture is grabbed (review I4)", not any(grabs), grabs)
    for panel in x.panels():
        panel._dirty = True  # (both changed at once)
    before = vr_panels.STATE["grabs"]
    tick()
    h.check("at most one picture grabbed per VR frame", vr_panels.STATE["grabs"] - before == 1,
            vr_panels.STATE["grabs"] - before)
    first, per_frame = s["panels"]._grabbed, []

    def another():
        before = vr_panels.STATE["grabs"]
        tick()
        per_frame.append(vr_panels.STATE["grabs"] - before)
        return s["panels"]._grabbed != first

    # (however long that takes: a busy machine had not come to it within 12 frames)
    h.wait_for(another, "the other picture is made too")
    # (in its turn: a widget slow to grab waits a little longer between its pictures, and the
    # first grab may set a repaint going that marks its panel again; never two in one frame)
    h.check("...the other one in its turn, one picture a frame at most", max(per_frame) <= 1, per_frame)


def x_panel_select():
    from fission180 import browser_ui

    tree = browser_ui.widget()
    x = s["panels"].windows.x
    body = s["body"]
    tree.refresh() if hasattr(tree, "refresh") else None
    h.wait_for(lambda: tree.row(body.Label) is not None, "the body's row in the browser")
    item = tree.row(body.Label)
    h.check("the body's row is in the browser", item is not None, tree.labels())
    if item is None or x.browser is None:
        return
    Gui.Selection.clearSelection()
    h.wait_for(lambda: not tree.selectedItems(), "the browser shows nothing selected (it follows the selection)")
    panel = x.browser
    point = tree.viewport().mapTo(tree, tree.label_point(item))
    px, py = panel.panel_pixel(point)
    click(aim(panel, px, py))
    h.wait_for(lambda: item.isSelected() or body in Gui.Selection.getSelection(),
               "a click on the body's row in the X panel selects it")


def x_panel_expand():
    from fission180 import browser_ui

    tree = browser_ui.widget()
    panel = s["panels"].windows.x.browser
    closed = None
    items = QtWidgets.QTreeWidgetItemIterator(tree)
    while items.value():
        item = items.value()
        if item.childCount() and not item.isExpanded() and not tree.visualItemRect(item).isEmpty():
            closed = item
            break
        items += 1
    h.check("a closed row with rows inside", closed is not None, tree.labels())
    if closed is None or panel is None:
        return
    s["expanded"] = closed.text(1)
    rect = tree.visualRect(tree.indexFromItem(closed, 1))
    arrow = tree.viewport().mapTo(tree, QtCore.QPoint(rect.left() - tree.indentation() // 2, rect.center().y()))
    x, y = panel.panel_pixel(arrow)
    click(aim(panel, x, y))
    h.wait_for(lambda: closed.isExpanded(), "a click on its arrow in the X panel opens %s" % closed.text(1))


def x_panel_closes():
    from fission180 import browser_ui

    ctx = s["ctx"]
    x = s["panels"].windows.x
    panels = x.panels()
    ctx.open_panel = None
    tick()
    h.check("open_panel None: the X panel goes", not x.is_open() and all(p.destroyed for p in panels))
    h.check("the browser stays on the desktop", browser_ui.widget().isVisible())


def double_click_list():
    """VR, 2026-12-14 (Home's tiles and the browser's sketches open with a double-click: Luca, "I
    can't create a new sketch or select a current one"): two trigger pulls on a list's row are a
    double-click, timed by the VR frame's clock (the test drives it), also when the second pull
    jerked the laser onto the next row (it lands on the first one's spot); two pulls further apart
    than the double-click time (by the frame's clock) are two clicks; a jerk past DOUBLE_SLOP_M
    is another click."""
    from fission180 import vr_panels, vr_panels_core

    ctx = s["ctx"]
    window = s["list_window"] = QtWidgets.QWidget()
    window.setProperty("fission180_vr_skip", True)  # (mirrored by hand here)
    window.setWindowTitle("VR rows")
    layout = QtWidgets.QVBoxLayout(window)
    rows = s["rows"] = QtWidgets.QListWidget()
    rows.addItems(["Row %d" % i for i in range(6)])
    layout.addWidget(rows)
    doubled = s["doubled"] = []
    rows.itemDoubleClicked.connect(lambda item: doubled.append(item.text()))
    window.resize(260, 220)
    window.show()
    h.wait_for(lambda: window.isVisible() and rows.visualItemRect(rows.item(2)).height() > 4, "the test list is shown")
    mirror = s["list_mirror"] = vr_panels.MirrorPanel("rows", window, 0.13, ctx.room.left, px_per_m=2000)
    mirror.set_pose(((0.05, 0.12, -0.05), NO_TURN))
    view = rows.viewport()
    first = rows.visualItemRect(rows.item(1)).center()
    step = rows.visualItemRect(rows.item(2)).center().y() - first.y()
    slop = vr_panels_core.double_slop(mirror.region_size()[0], mirror.width_m)
    h.check("the next row is within DOUBLE_SLOP_M (a jerk onto it)", step < slop, (step, slop))
    on_first = aim_widget(mirror, view, first)
    jerked = aim_widget(mirror, view, first + QtCore.QPoint(3, step))
    click(on_first)
    click(jerked)
    h.wait_for(lambda: tick() or doubled, "two quick trigger pulls: a double-click")
    h.check("a double-click on the row pulled first, though the laser jerked onto the next",
            doubled == ["Row 1"], doubled)
    click(on_first)
    tick(dt=0.5)  # (the frame's clock: half a second later)
    click(on_first)
    tick()
    tick()
    h.check("two pulls further apart than the double-click time are two clicks", doubled == ["Row 1"], doubled)
    far = aim_widget(mirror, view, first + QtCore.QPoint(0, int(slop) + 4))
    tick(dt=0.5)
    click(on_first)
    click(far)
    tick()
    tick()
    h.check("a second pull further than DOUBLE_SLOP_M away is another click", doubled == ["Row 1"], doubled)
    # Review, round 4: VR's Shift (the left trigger held, shown as "+": vr_view sets
    # pointer.set_vr_shift) reaches the panels too: the press and the release of a pull carry
    # Shift, as Shift + click's do on the desktop (a widget that reads its event's modifiers acts
    # on it). (Qt's own range selection in a list also reads the app's keyboard state, which only
    # real input sets: a Shift range in a list is a known limit, docs/fission180/vr-view.md.)
    from fission180 import pointer

    seen = []

    class Buttons(QtCore.QObject):
        def eventFilter(self, obj, event):
            try:  # (nothing may leave an event filter: PySide crashes on it)
                if event.type() in (QtCore.QEvent.MouseButtonPress, QtCore.QEvent.MouseButtonRelease):
                    seen.append(bool(event.modifiers() & QtCore.Qt.ShiftModifier))
            except Exception as exc:
                seen.append(repr(exc))
            return False

    watcher = Buttons(view)
    view.installEventFilter(watcher)
    tick(dt=0.5)
    click(aim_widget(mirror, view, rows.visualItemRect(rows.item(1)).center()))
    tick(dt=0.5)
    pointer.set_vr_shift(True)
    try:
        click(aim_widget(mirror, view, rows.visualItemRect(rows.item(3)).center()))
    finally:
        pointer.set_vr_shift(False)
    tick()
    view.removeEventFilter(watcher)
    h.check("a pull with VR's Shift held: its press and release carry Shift (a pull without it: none)",
            seen == [False, False, True, True], seen)
    mirror.destroy()
    window.hide()
    tick(None)


def home_screen():
    """The Home page in VR (vr_home; Luca, 2026-12-14: "There's no home screen"): while the Home
    tab is in front, a screen straight ahead of the head (1 m, a little lower), in the room, facing
    the eyes, readable; its picture is the desktop's Home page; it never moves with the head; the
    trigger on Home's search box gives it the keyboard and VR's text keyboard comes for it (no
    typing note over the screen); the design's tab in front again: the screen goes."""
    from fission180 import home_ui, vr_home, vr_home_core as core
    from fission180 import vr_math as vm

    ctx = s["ctx"]
    area = Gui.getMainWindow().findChild(QtWidgets.QMdiArea)
    # (not area.activeSubWindow(): there is none while another window is the active one, and Home
    # then stayed in front of the design for all that follows)
    s["design_sub"] = next(sub for sub in area.subWindowList() if sub is not home_ui.subwindow())
    screens = s["panels"].windows.screens
    screen = screens.screen  # (one big screen for every flat page: which one, state() says)

    def home_shown():
        return screens.state()["home"]

    h.check("no Home screen while the design is in front", not home_shown() and not screen.shown(), screens.state())
    home_ui.show()
    h.wait_for(lambda: tick() or home_shown(), "the Home tab in front: the Home screen in VR")
    panel = screen.panel
    page = home_ui.view()
    h.check("the Home screen shows the desktop's Home page", panel.widget is page)
    h.check("...in the room (not on a controller)", panel.parent == ctx.room.overlay)
    h.check("...straight ahead, %.1f m away, a little under the eyes" % core.HOME_DISTANCE,
            all(abs(a - b) < 1e-6 for a, b in zip(panel.pose[0], (0.0, HEAD[1] - core.HOME_DROP, -core.HOME_DISTANCE))),
            panel.pose[0])
    normal = vm.qrot(panel.pose[1], (0.0, 0.0, 1.0))
    h.check("...facing the eyes", vm.dot(normal, vm.normalized(vm.sub(HEAD[:3], panel.pose[0]))) > 0.999, normal)
    h.check("...readable (at least %d pixels a metre), at most %.1f m wide" % (core.HOME_PX_PER_M, core.HOME_MAX_W),
            panel.px_per_m >= core.HOME_PX_PER_M - 1e-6 and panel.width_m <= core.HOME_MAX_W + 1e-6,
            (panel.px_per_m, panel.width_m))
    h.wait_for(lambda: tick() or (panel.digest is not None and panel.digest == panel.desktop_digest()),
               "the Home screen's picture is the desktop's Home page")
    stays_put([panel], "the Home screen")
    click(aim_widget(panel, page.search))
    keyboard = s["keyboard"]
    h.wait_for(lambda: tick() or (page.search.hasFocus() and keyboard.visible() and keyboard.field is page.search),
               "the trigger on Home's search box: it has the keyboard, VR's keyboard comes for it")
    h.check("...not the number pad, and no typing note over the screen (VR's keyboard types words)",
            not (s["keypad"].visible() and s["keypad"].field is page.search) and screen.note is None,
            (s["keypad"].field, screen.note))
    type_on_keyboard(["Enter"])  # (as a person ends it: Enter on the keyboard)
    h.wait_for(lambda: tick() or not keyboard.visible(), "Enter on VR's keyboard: it steps aside")
    area.setActiveSubWindow(s["design_sub"])
    h.wait_for(lambda: tick() or not screen.shown(), "the design's tab in front: the Home screen goes")
    h.check("...its panel is gone", panel.destroyed)
    h.check("...and it is the design that is in front", s["design_sub"].isMaximized())
    tick()


def message_box():
    ctx = s["ctx"]
    box = s["question"] = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Question, "VR question", "Keep going?",
                                                QtWidgets.QMessageBox.Ok | QtWidgets.QMessageBox.Cancel)
    box.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(box) is not None, "the message box becomes a panel in VR")
    panel = popups.panel_for(box)
    h.check("a message box sits on the left side of the left controller (Luca)", left_side(panel),
            (panel.parent == ctx.room.left, in_plane(panel, panel.width_m / 2.0)))
    stays_put([panel], "the message box")
    ok = box.button(QtWidgets.QMessageBox.Ok)
    click(aim_widget(panel, ok))
    h.wait_for(lambda: not box.isVisible(), "a click on OK in VR answers the message box")
    h.check("...with OK", box.clickedButton() is ok)
    tick()
    tick()
    h.check("its panel goes with it", panel.destroyed)


def menu_popup():
    menu = s["menu"] = QtWidgets.QMenu()
    s["chosen"] = []
    for text in ("First", "Second", "Third"):
        menu.addAction(text, lambda t=text: s["chosen"].append(t))
    menu.popup(QtCore.QPoint(700, 400))
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(menu) is not None, "the menu becomes a panel in VR")
    panel = popups.panel_for(menu)
    h.check("a pop-up menu sits on the left side of the left controller", left_side(panel),
            (panel.parent == s["ctx"].room.left, in_plane(panel, panel.width_m / 2.0)))
    second = [a for a in menu.actions() if a.text() == "Second"][0]
    spot = menu.actionGeometry(second).center()
    hover(panel, menu, spot)
    on_second = aim_widget(panel, menu, spot)
    h.wait_for(lambda: tick(on_second) or menu.activeAction() is second, "the laser on Second lights it")
    tick(on_second, trigger=1.0)
    tick(on_second)
    h.wait_for(lambda: s["chosen"] == ["Second"], "a click on Second in VR chooses it")
    h.wait_for(lambda: not menu.isVisible(), "the menu closes")
    tick()
    tick()
    h.check("its panel goes with it", panel.destroyed)


def dialogs_side_by_side():
    """Several windows at once: side by side on the left of the left controller (the newest
    nearest it), their tops in a line, never overlapping; a tall one at most DIALOG_MAX_H tall;
    none moves when the head turns."""
    from fission180 import vr_panels_core

    ctx = s["ctx"]
    tall = s["tall"] = QtWidgets.QDialog()
    tall.setWindowTitle("VR tall")
    layout = QtWidgets.QVBoxLayout(tall)
    for i in range(14):
        layout.addWidget(QtWidgets.QCheckBox("Option %d" % (i + 1)))
    tall.resize(280, 900)
    tall.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(tall) is not None, "the tall dialog becomes a panel")
    note = s["note_box"] = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Information, "VR note", "Second window",
                                                 QtWidgets.QMessageBox.Ok)
    note.show()
    h.wait_for(lambda: tick() or popups.panel_for(note) is not None, "the message box becomes a panel too")
    tick()
    first, second = popups.panel_for(tall), popups.panel_for(note)
    h.check("both on the left side of the left controller", left_side(first) and left_side(second),
            (in_plane(first, first.width_m / 2.0), in_plane(second, second.width_m / 2.0)))
    near_edge = in_plane(second, second.width_m / 2.0)[0]
    h.check("the newest nearest the controller", abs(near_edge + vr_panels_core.LEFT_GAP) < 1e-6, near_edge)
    gap = in_plane(second, -second.width_m / 2.0)[0] - in_plane(first, first.width_m / 2.0)[0]
    h.check("side by side, not overlapping", gap >= vr_panels_core.LEFT_STACK_GAP - 1e-6, gap)
    tops = (in_plane(first, 0.0, first.height_m / 2.0)[1], in_plane(second, 0.0, second.height_m / 2.0)[1])
    h.check("their tops in a line", abs(tops[0] - tops[1]) < 1e-6, tops)
    h.check("the tall dialog is at most %.2f m tall (readable, not reaching the floor)" % vr_panels_core.DIALOG_MAX_H,
            abs(first.height_m - vr_panels_core.DIALOG_MAX_H) < 1e-6, first.height_m)
    stays_put([first, second], "two dialogs")
    note.button(QtWidgets.QMessageBox.Ok).click()
    h.wait_for(lambda: tick() or second.destroyed, "the message box's panel goes when it closes")
    tick()
    edge = in_plane(first, first.width_m / 2.0)[0]
    h.check("the other moves in next to the controller", abs(edge + vr_panels_core.LEFT_GAP) < 1e-6, edge)
    tall.reject()
    h.wait_for(lambda: tick() or first.destroyed, "the tall dialog's panel goes")


def combo_list():
    """A drop-down list of a dialog on the left controller sits on that dialog (where it is on
    the desktop) and a click in VR chooses from it."""
    from fission180 import vr_panels_core

    ctx = s["ctx"]
    dialog = s["combo_dialog"] = QtWidgets.QDialog()
    dialog.setWindowTitle("VR combo")
    layout = QtWidgets.QVBoxLayout(dialog)
    combo = s["combo"] = QtWidgets.QComboBox()
    combo.addItems(["Join", "Cut", "Intersect", "New Body"])
    layout.addWidget(combo)
    dialog.resize(240, 80)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the combo's dialog becomes a panel")
    panel = popups.panel_for(dialog)
    click(aim_widget(panel, combo))
    h.wait_for(lambda: tick() or combo.view().isVisible(), "a click in VR opens the combo's list")
    container = combo.view().window()
    h.wait_for(lambda: tick() or popups.panel_for(container) is not None, "the list becomes a panel")
    listed = popups.panel_for(container)
    h.check("the list sits on its dialog, on the left controller",
            listed.parent == ctx.room.left and abs(in_plane(listed)[2] - in_plane(panel)[2]) < 0.05,
            (listed.parent == ctx.room.left, in_plane(listed), in_plane(panel)))
    view = combo.view()
    rect = view.visualRect(view.model().index(1, 0))
    hover(listed, view.viewport(), rect.center())
    click(aim_widget(listed, view.viewport(), rect.center()))
    h.wait_for(lambda: tick() or combo.currentText() == "Cut", "a click on Cut in VR chooses it")
    dialog.reject()
    h.wait_for(lambda: tick() or panel.destroyed, "the combo's dialog's panel goes")


class PointerRecorder:
    """The 3D view's mouse as the pointer layer drives it (vr_pointer.Pointer), written down."""

    def __init__(self, view):
        self.view = view
        self.calls = []

    def move(self, origin, direction, pick_mm):
        self.calls.append(("move",))
        return None

    def button(self, name, down):
        self.calls.append((name, down))

    def wheel(self, steps):
        self.calls.append(("wheel", steps))

    def leave(self):
        self.calls.append(("leave",))


def menu_closed_by_3d_press():
    """A trigger press in the 3D scene while a pop-up menu is open closes the menu and goes no
    further, as a real mouse click outside a menu does (the pointer layer: vr_pointer)."""
    from fission180 import vr_pointer

    ctx = s["ctx"]
    menu = s["menu2"] = QtWidgets.QMenu()
    s["chosen2"] = []
    for text in ("Alpha", "Beta"):
        menu.addAction(text, lambda t=text: s["chosen2"].append(t))
    menu.popup(QtCore.QPoint(700, 400))
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(menu) is not None, "the second menu becomes a panel in VR")
    panel = popups.panel_for(menu)
    h.check("the menu is the open pop-up", QtWidgets.QApplication.activePopupWidget() is menu,
            QtWidgets.QApplication.activePopupWidget())
    made = []
    layer = vr_pointer.Layer(make_pointer=lambda view: made.append(PointerRecorder(view)) or made[-1])
    ctx.view = "the 3D view"  # (the recorder stands in for it)
    scene = ((2.0, 1.5, 2.0), (0.0, -1.0, 0.0))  # behind you, down at the floor: no panel there
    try:
        tick(scene, pointer=layer)
        h.check("the laser is in the 3D scene (no panel has it)", ctx.laser.claimed is None, ctx.laser.claimed)
        tick(scene, trigger=1.0, pointer=layer)
        h.wait_for(lambda: tick(scene, trigger=1.0, pointer=layer) or not menu.isVisible(),
                   "a trigger press in the 3D scene closes the open menu")
        tick(scene, pointer=layer)
        calls = made[-1].calls if made else []
        h.check("...and goes no further: the 3D view gets neither the press nor its release",
                made and not [c for c in calls if c[0] in ("left", "right")], calls)
        h.check("nothing of the menu was chosen", not s["chosen2"], s["chosen2"])
        tick(scene, trigger=1.0, pointer=layer)
        tick(scene, pointer=layer)
        calls = made[-1].calls if made else []
        h.check("no pop-up open: the next press goes to the 3D view",
                ("left", True) in calls and ("left", False) in calls, calls)
    finally:
        layer.close()
        ctx.view = None
    tick()
    tick()
    h.check("the menu's panel goes with it", panel.destroyed)


def typing_note():
    dialog = s["ask"] = QtWidgets.QInputDialog()
    dialog.setInputMode(QtWidgets.QInputDialog.TextInput)
    dialog.setLabelText("Name")
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the text question becomes a panel")
    item = [i for i in popups.shown.values() if i.widget is dialog][0]
    h.check("a window that needs a typed name gets the keyboard note", item.note is not None and item.note.visible)
    h.check("the note sits above its panel (up the palette's plane)", item.note is not None
            and item.note.parent == item.panel.parent and in_plane(item.note)[1] > in_plane(item.panel)[1],
            item.note and (item.note.parent == item.panel.parent, in_plane(item.note), in_plane(item.panel)))
    dialog.reject()
    tick()
    tick()
    h.check("the note goes with it", item.note is not None and item.note.destroyed)


def task_panel():
    from fission180 import taskui

    Gui.Selection.clearSelection()
    h.ribbon("Fillet")
    h.wait_for(lambda: taskui.current() is not None, "the Fillet dialog is open")
    popups = s["panels"].windows.popups

    def task_item():
        tick()
        found = [i for i in popups.shown.values() if i.kind == "task"]
        return found[0] if found else None

    h.wait_for(lambda: task_item() is not None, "the command's task panel becomes a panel in VR")
    item = task_item()
    h.check("it sits on the left side of the left controller", left_side(item.panel),
            in_plane(item.panel, item.panel.width_m / 2.0))
    from fission180 import vr_panels_core

    h.check("...at most %.2f m tall (a tall dialog is shown smaller)" % vr_panels_core.DIALOG_MAX_H,
            item.panel.height_m <= vr_panels_core.DIALOG_MAX_H + 1e-6, item.panel.height_m)
    cancel = taskui.dialog_button("reject")
    h.check("its Cancel button is on it", cancel is not None and item.widget.isAncestorOf(cancel))
    if cancel is None or not item.widget.isAncestorOf(cancel):
        return
    rect = item.panel._rect
    inside = cancel.mapTo(item.widget, cancel.rect().center())
    h.check("the panel shows the dialog down to its buttons", rect.contains(inside), (rect, inside))
    click(aim_widget(item.panel, cancel))
    h.wait_for(lambda: tick() or not Gui.Control.activeDialog(), "Cancel clicked in VR closes the Fillet dialog")
    h.wait_for(lambda: task_item() is None, "the task panel's panel goes with it")


def extrude_pad():
    """Review I2: Extrude's value box beside its arrow never takes the keyboard (numbers typed on
    the 3D view go to it): the pad comes for it, and 2 5 = extrudes 25 mm (Enter in the box is OK,
    as on the desktop)."""
    from fission180 import taskui

    ctx = s["ctx"]
    ctx.view = Gui.ActiveDocument.ActiveView
    s["volume"] = h.solid_volume()
    tip = s["body"].Tip
    top = [i + 1 for i, f in enumerate(tip.Shape.Faces) if abs(f.CenterOfMass.z - 10.0) < 1e-6]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, "Face%d" % top[0])
    h.fit()
    h.ribbon("Extrude")
    h.wait_for(lambda: taskui.current() is not None and taskui.current().value_boxes.current() is not None,
               "Extrude's dialog with the value box beside its arrow")
    box = taskui.current().value_boxes.current()
    h.check("the box does not have the keyboard", QtWidgets.QApplication.focusWidget() is not box)
    h.wait_for(lambda: tick() or s["keypad"].visible(), "the number pad comes for Extrude's value box")
    h.check("...typing the way typing on the 3D view goes", s["keypad"].mode == "view", s["keypad"].mode)
    h.check("...on the left controller as always (not beside the arrow)", s["keypad"].panel.parent == ctx.room.left)
    type_on_pad(["2"])
    h.wait_for(lambda: tick() or box.text() == "2", "2 on the pad goes into the arrow's box")
    type_on_pad(["5", "Enter"])
    h.wait_for(lambda: tick() or taskui.current() is None, "Enter on the pad is Enter in the box: Extrude is done")
    h.wait_for(lambda: abs(h.solid_volume() - s["volume"] * 3.5) < 1e-6,
               "2 5 Enter on the pad extruded the 40 x 30 top 25 mm (40 x 30 x 35)")
    h.wait_for(lambda: tick() or not s["keypad"].visible(), "no box shown: the pad goes")


def extrude_pad_behind():
    """Another window of Fission's is the active one (a panel that floats, the AI's): the box never
    gets the keyboard's focus, and each digit replaced the one before: 2 5 on the pad gave 5
    (2026-12-29)."""
    from fission180 import taskui

    ctx = s["ctx"]
    other = s["other"] = QtWidgets.QWidget()
    other.setWindowTitle("Another window")
    other.show()
    ctx.view = Gui.ActiveDocument.ActiveView
    tip = s["body"].Tip
    top = max(range(len(tip.Shape.Faces)), key=lambda i: tip.Shape.Faces[i].CenterOfMass.z) + 1
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, "Face%d" % top)
    h.fit()
    h.ribbon("Extrude")
    h.wait_for(lambda: taskui.current() is not None and taskui.current().value_boxes.current() is not None,
               "Extrude's dialog with the value box beside its arrow")
    panel, box = taskui.current(), taskui.current().value_boxes.current()
    other.activateWindow()
    h.wait_for(lambda: QtWidgets.QApplication.activeWindow() is other, "the other window is the active one")
    h.wait_for(lambda: tick() or s["keypad"].visible(), "the number pad comes for Extrude's value box")
    guard = panel.typing
    type_on_pad(["2"])
    h.wait_for(lambda: tick() or box.text() == "2", "2 on the pad goes into the arrow's box")
    h.check("...which does not have the keyboard", not box.hasFocus())
    guard.last = (guard.last[0], guard.last[1] - 2 * guard.BURST)  # (as after a while: the laser goes to the next key)
    type_on_pad(["5"])
    h.wait_for(lambda: tick() or (not guard.on_their_way and box.text() != "2"), "5 on the pad goes there too")
    h.check("...after the 2: 25", box.text() == "25", box.text())
    h.check("the next key typed on the view goes on with it", box.being_typed())
    panel.distance.set_value(8.0)  # (the arrow was dragged since)
    h.check("...unless the value came from elsewhere since: that one is replaced", not box.being_typed())
    panel.reject()
    h.wait_for(lambda: tick() or taskui.current() is None, "the dialog is closed")
    other.close()
    other.deleteLater()
    Gui.getMainWindow().activateWindow()
    h.wait_for(lambda: QtWidgets.QApplication.activeWindow() is Gui.getMainWindow(), "Fission's window is the active one again")


def extrude_negative():
    """Luca: "I can't do any negative numbers, which sucks if I want to extrude into a body":
    "−" is the first key: Extrude on the top face, − 5 Enter cuts 5 mm into the box."""
    from fission180 import taskui

    ctx = s["ctx"]
    ctx.view = Gui.ActiveDocument.ActiveView
    volume = h.solid_volume()
    tip = s["body"].Tip
    zs = [f.CenterOfMass.z for f in tip.Shape.Faces]
    top = [i + 1 for i, f in enumerate(tip.Shape.Faces) if abs(f.CenterOfMass.z - max(zs)) < 1e-6]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(App.ActiveDocument.Name, tip.Name, "Face%d" % top[0])
    h.fit()
    h.ribbon("Extrude")
    h.wait_for(lambda: taskui.current() is not None and taskui.current().value_boxes.current() is not None,
               "Extrude's dialog with the value box beside its arrow")
    box = taskui.current().value_boxes.current()
    h.wait_for(lambda: tick() or s["keypad"].visible(), "the number pad comes for Extrude's value box")
    type_on_pad(["−"])
    h.wait_for(lambda: tick() or box.text() == "-", "− as the first key on the pad: a minus sign in the box")
    type_on_pad(["5", "Enter"])
    h.wait_for(lambda: tick() or taskui.current() is None, "Enter: Extrude is done")
    h.wait_for(lambda: abs(h.solid_volume() - (volume - 40 * 30 * 5)) < 1e-6,
               "− 5 Enter on the pad cut 5 mm into the box (40 x 30 x 5 less)")


def sketch_pad_start():
    App.newDocument("VRSketch")
    h.fit()
    h.ribbon("Create Sketch")


def sketch_pad_plane():
    from Fission180Tests.gui import plane_input as pl

    pl.click_square("XY_Plane")


sketch_pad_plane.done = lambda: h.in_sketch() is not None
sketch_pad_plane.done_what = "a sketch open on XY"


def sketch_pad_line():
    """Review I2: a sketch tool's length box (it never takes the keyboard) gets the pad."""
    from Fission180Tests.gui import sketch_input as si
    from Fission180Tests.gui import sketch_tools_steps as st

    ctx = s["ctx"]
    ctx.view = Gui.ActiveDocument.ActiveView
    st.s["sk"] = h.in_sketch()
    s["geometry"] = len(st.sketch().Geometry)
    si.menu_item("CREATE", "Midpoint Line")
    h.wait_for(lambda: st.tool_title() == "Midpoint Line", "Midpoint Line runs")
    st.click(App.Vector(-35, 25, 0))
    st.hover(App.Vector(-15, 26, 0))
    h.wait_for(lambda: tick() or s["keypad"].visible(), "the number pad comes for the line's length box")
    h.check("...in the 3D view's typing", s["keypad"].mode == "view", s["keypad"].mode)
    type_on_pad(["3", "0", "Enter"])
    h.wait_for(lambda: tick() or len(st.sketch().Geometry) > s["geometry"], "3 0 Enter on the pad draws the line")
    lines = [g for g in st.sketch().Geometry[s["geometry"]:] if g.TypeId == "Part::GeomLineSegment"]
    h.check("the line is 30 mm long", lines and abs(lines[0].length() - 30.0) < 1e-6,
            [g.length() for g in lines])
    st.esc()
    h.wait_for(lambda: tick() or st.tool() is None, "Esc ends Midpoint Line")
    h.wait_for(lambda: tick() or not s["keypad"].visible(), "no box shown: the pad goes")


EYE = (0.15, 1.45, -0.25)  # where the laser starts for the sketch (room)
SKETCH_AT = (0.0, 1.0, -0.6)  # the sketch's origin in the room while the rectangle is drawn


def at_sketch(x, y):
    """The laser from EYE onto the sketch point (mm)."""
    from fission180 import vr_math as vm

    target = s["ctx"].world.to_room((x, y, 0.0))
    return EYE, vm.normalized(vm.sub(target, EYE))


def field_now():
    """The value field the pad types into and its text (FreeCAD's box of the rectangle)."""
    from fission180 import vr_keypad

    field = s["keypad"].field
    try:
        return field, vr_keypad.field_text(field) if field is not None else None
    except RuntimeError:
        return None, None


def rectangle(name, away):
    """FreeCAD's 2-Point Rectangle (a multi-point sketch tool with FreeCAD's own value boxes) with
    the real VR pointer: Luca's "entirely broken" pad, reproduced and fixed. A click at 0, 0, the
    laser resting at 30, 20, then brought over to the pad (on its way it crosses the sketch far
    to the left); on the pad: 1 2 5 is 125 (it was 5), ⌫ ⌫ ⌫ 4 0, Next (the second value: Tab),
    2 5, Enter: a 40 x 25 rectangle from 0, 0 towards where the laser rested (FreeCAD takes the
    direction from the pointer: it went to -40 when the shape followed the laser's way to the
    pad), and the 3D view got no pointer move while the laser was on the pad. away: another
    program in front (Fission not the desktop's active window, as with the headset on)."""

    def step():
        from fission180 import vr_pointer
        from Fission180Tests.gui import sketch_tools_steps as st

        ctx = s["ctx"]
        ctx.view = Gui.ActiveDocument.ActiveView
        st.s["sk"] = sk = h.in_sketch()
        if away and s.get("rect_lines"):
            # The first round's rectangle goes first: the same 40 x 25 drawn again would lie on
            # its lines, and a line or rectangle drawn on an edge uses that edge (no lines on top
            # of lines, sketch_infer._absorb_twins), so nothing new would be drawn.
            sk.delGeometries(sorted(s.pop("rect_lines"), reverse=True))
            sk.solve()
            App.ActiveDocument.recompute()
            h.settle()
        other = None
        if away:
            other = s["other"] = QtWidgets.QWidget()
            other.setWindowTitle("Another program")
            other.resize(220, 100)
            other.show()
            other.activateWindow()
            h.wait_for(lambda: QtWidgets.QApplication.activeWindow() is other, "another window is the active one")
        count = len(sk.Geometry)
        ctx.world.position = SKETCH_AT
        layer = s["pointer_layer"] = vr_pointer.Layer()
        try:
            h.ribbon("2-Point Rectangle")
            h.settle()
            for point in ((-20, -15), (-8, -6), (0, 0), (0, 0)):
                tick(at_sketch(*point), pointer=layer)
            tick(at_sketch(0, 0), trigger=1.0, pointer=layer)
            tick(at_sketch(0, 0), pointer=layer)
            for point in ((6, 4), (15, 10), (30, 20), (30, 20)):
                tick(at_sketch(*point), pointer=layer)
            h.wait_for(lambda: tick(at_sketch(30, 20), pointer=layer) or s["keypad"].visible(),
                       "%s: the number pad comes for the rectangle's value box" % name)
            for _ in range(4):
                tick(at_sketch(30, 20), pointer=layer, dt=1.0 / 72)  # (resting there a moment)
            # the hand brings the laser over to the pad on the left hand in a quarter of a second:
            # on its way it crosses the sketch's plane far to the left of the first corner
            start, end = at_sketch(30, 20), pad_ray()
            for i in range(1, 19):
                f = i / 19.0
                ray = (tuple(a + (b - a) * f for a, b in zip(start[0], end[0])),
                       tuple(a + (b - a) * f for a, b in zip(start[1], end[1])))
                tick(ray, pointer=layer, dt=1.0 / 72)
            tick(pad_ray(), pointer=layer, dt=1.0 / 72)  # (landed: the view's pointer went back
            # where the laser rested, vr_pointer_core.rest_sample)
            first = s["keypad"].field
            sent = layer.pointer.sent if layer.pointer is not None else 0
            h.check("%s: FreeCAD's own value box, typed into as a field" % name,
                    s["keypad"].mode == "field" and isinstance(first, QtWidgets.QAbstractSpinBox),
                    (s["keypad"].mode, first))
            for key, want in (("1", "1"), ("2", "12"), ("5", "125")):
                type_on_pad([key])
                for _ in range(4):
                    tick(pad_ray(), pointer=layer)  # (the laser stays on the pad between keys)
                h.check("%s: %s on the pad, the box reads %s" % (name, key, want), field_now()[1] == want, field_now())
            if not away:
                picture("sketch-pad", (-0.05, 0.0, 0.0))
            type_on_pad(["⌫", "⌫", "⌫", "4", "0"])
            h.wait_for(lambda: tick(pad_ray(), pointer=layer) or field_now()[1] == "40", "%s: back to 40" % name)
            type_on_pad(["Next"])
            h.wait_for(lambda: tick(pad_ray(), pointer=layer) or (s["keypad"].field is not None
                                                                   and s["keypad"].field is not first),
                       "%s: Next goes to the rectangle's second value (Tab)" % name)
            type_on_pad(["2", "5"])
            h.wait_for(lambda: tick(pad_ray(), pointer=layer) or field_now()[1] == "25", "%s: 25 there" % name)
            now = layer.pointer.sent if layer.pointer is not None else 0
            h.check("%s: no pointer move reached the 3D view while the laser was on the pad (the shape "
                    "stays put)" % name, now == sent, (sent, now))
            type_on_pad(["Enter"])
            h.wait_for(lambda: tick(pad_ray(), pointer=layer) or len(sk.Geometry) >= count + 4,
                       "%s: Enter on the pad draws the rectangle" % name)
            lines = [g for g in sk.Geometry[count:] if g.TypeId == "Part::GeomLineSegment"]
            xs = [c for g in lines for c in (g.StartPoint.x, g.EndPoint.x)]
            ys = [c for g in lines for c in (g.StartPoint.y, g.EndPoint.y)]
            box = (round(min(xs), 6), round(max(xs), 6), round(min(ys), 6), round(max(ys), 6)) if xs else None
            h.check("%s: a 40 x 25 rectangle from 0, 0 towards where the laser pointed" % name,
                    box == (0.0, 40.0, 0.0, 25.0), box)
            if not away:
                s["rect_lines"] = list(range(count, len(sk.Geometry)))
        finally:
            layer.close()
            ctx.world.position = (0.0, 0.0, 0.0)
            st.esc()
            h.wait_for(lambda: tick() or not s["keypad"].visible(), "%s: Esc ends the tool, the pad goes" % name)
            if other is not None:
                other.close()
                other.deleteLater()
                Gui.getMainWindow().activateWindow()
                h.wait_for(lambda: QtWidgets.QApplication.activeWindow() is Gui.getMainWindow(),
                           "Fission's window is the active one again")

    step.__name__ = "rectangle_" + name
    return step


def pad_ray(label="5"):
    """The laser resting on the pad (on a key, no press)."""
    keypad = s["keypad"]
    x, y = keypad.key_pixel(label)
    return aim(keypad.panel, x, y)


def picture(name, look_at):
    """What the left hand holds (the pad and the dialogs in place), seen square to the Y
    palette's plane from 45 cm, look_at (x, y in that plane) in the middle; saved in the test
    output folder as vr_panels-<name>.png. A plain box stands in for the controller and a thin
    half circle shows the ring's inner edge."""
    from fission180 import vr_keypad_core, vr_math as vm, vr_menus_core, vr_panels

    try:
        tick()
        grip = (LEFT_GRIP[:3], LEFT_GRIP[3:])
        # the eye 45 cm in front of the palette's plane, square to it (its x to the right, its
        # y up): the panels as they are read
        eye = vm.pose_mul(grip, vm.pose_mul(vr_panels.hand_frame(), ((look_at[0], look_at[1], 0.45), NO_TURN)))
        root = coin.SoSeparator()
        camera = coin.SoPerspectiveCamera()
        camera.position.setValue(*eye[0])
        camera.orientation.setValue(coin.SbRotation(*eye[1]))
        camera.heightAngle = 0.75
        camera.nearDistance = 0.05
        camera.farDistance = 5.0
        root.addChild(camera)
        root.addChild(coin.SoDirectionalLight())
        hand = coin.SoSeparator()
        place = coin.SoTransform()
        place.translation.setValue(*grip[0])
        place.rotation.setValue(coin.SbRotation(*grip[1]))
        hand.addChild(place)
        stand_in = coin.SoSeparator()
        colour = coin.SoMaterial()
        colour.diffuseColor.setValue(0.55, 0.57, 0.62)
        stand_in.addChild(colour)
        cube = coin.SoCube()
        cube.width, cube.height, cube.depth = 0.035, 0.035, 0.11
        stand_in.addChild(cube)
        hand.addChild(stand_in)
        ring = coin.SoSeparator()
        frame = vr_panels.hand_frame()
        ring_place = coin.SoTransform()
        ring_place.translation.setValue(*frame[0])
        ring_place.rotation.setValue(coin.SbRotation(*frame[1]))
        ring.addChild(ring_place)
        ring_colour = coin.SoBaseColor()
        ring_colour.rgb.setValue(0.25, 0.65, 0.95)
        ring.addChild(ring_colour)
        radius = vr_keypad_core.ring_inner(vr_menus_core)
        points = coin.SoCoordinate3()
        points.point.setValues(0, 65, [(radius * math.cos(math.pi * (i / 64.0 - 0.5)),
                                        radius * math.sin(math.pi * (i / 64.0 - 0.5)), 0.0) for i in range(65)])
        ring.addChild(points)
        ring.addChild(coin.SoLineSet())
        hand.addChild(ring)
        hand.addChild(s["ctx"].room.left)
        root.addChild(hand)
        renderer = Gui.SoQtOffscreenRenderer(1200, 900)
        try:
            renderer.setBackgroundColor(0.08, 0.09, 0.11)
        except Exception:
            pass
        path = os.path.join(h.OUT_DIR, "vr_panels-%s.png" % name)
        ok = renderer.render(root)
        renderer.writeToImage(path)
        h.check("a picture of %s saved" % name, ok and os.path.exists(path), path)
        h.note("vr", "picture: %s" % path)
    except Exception as exc:
        h.check("a picture of %s saved" % name, False, exc)


def type_on_pad(keys):
    keypad = s["keypad"]
    for label in keys:
        x, y = keypad.key_pixel(label)
        click(aim(keypad.panel, x, y))


def type_on_keyboard(keys):
    """Keys of VR's text keyboard (vr_keyboard) pressed with the laser, each at its pixel."""
    keyboard = s["keyboard"]
    for label in keys:
        x, y = keyboard.key_pixel(label)
        click(aim(keyboard.panel, x, y))


def pad_in_ring(pad):
    """The pad's corners inside the Y palette's ring's inner radius, right of the controller."""
    from fission180 import vr_keypad_core, vr_menus_core

    ring = vr_keypad_core.ring_inner(vr_menus_core)
    corners = [in_plane(pad, sx * pad.width_m / 2.0, sy * pad.height_m / 2.0) for sx in (-1, 1) for sy in (-1, 1)]
    inside = all(math.hypot(c[0], c[1]) <= ring - vr_keypad_core.PAD_EDGE + 1e-6 for c in corners)
    right = all(c[0] >= vr_keypad_core.PAD_GAP - 1e-6 for c in corners)
    return pad.parent == s["ctx"].room.left and inside and right, (ring, corners)


def keypad_line():
    from fission180 import vr_keypad_core

    dialog = s["value_dialog"] = QtWidgets.QDialog()
    dialog.setWindowTitle("VR value")
    layout = QtWidgets.QVBoxLayout(dialog)
    name = s["name_edit"] = QtWidgets.QLineEdit("Bracket")  # (a name: typed on the keyboard)
    layout.addWidget(name)
    edit = s["edit"] = QtWidgets.QLineEdit("7")
    edit.setValidator(QtGui.QDoubleValidator(edit))  # (a number)
    layout.addWidget(edit)
    edit2 = s["edit2"] = QtWidgets.QLineEdit("1")
    edit2.setValidator(QtGui.QDoubleValidator(edit2))
    layout.addWidget(edit2)
    layout.addWidget(QtWidgets.QPushButton("Other"))
    s["returns"] = []
    edit.returnPressed.connect(lambda: s["returns"].append(edit.text()))
    edit2.returnPressed.connect(lambda: s["returns"].append(edit2.text()))
    dialog.resize(260, 150)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the value dialog becomes a panel")
    panel = popups.panel_for(dialog)
    h.check("no number pad before a field has the keyboard",
            not s["keypad"].visible() or s["keypad"].field is name, s["keypad"].field)
    click(aim_widget(panel, name))
    h.wait_for(lambda: tick() or QtWidgets.QApplication.focusWidget() is name, "the name field has the keyboard")
    # (review M5 had names typed on the real keyboard; the VR audit, 2026-12-14: "you can't type
    # words": a field that takes text brings VR's text keyboard, never the number pad)
    h.wait_for(lambda: tick() or (s["keyboard"].visible() and s["keyboard"].field is name),
               "VR's text keyboard comes for a name field")
    h.check("...not the number pad (one way to type words)", s["keypad"].field is not name, s["keypad"].field)
    click(aim_widget(panel, edit))
    h.wait_for(lambda: tick() or QtWidgets.QApplication.focusWidget() is edit,
               "a click in VR gives the line edit the keyboard")
    h.wait_for(lambda: tick() or (s["keypad"].visible() and s["keypad"].field is edit),
               "the number pad comes for the focused line edit")
    h.check("...not VR's keyboard (a value)", s["keyboard"].field is not edit, s["keyboard"].field)
    pad = s["keypad"].panel
    inside, detail = pad_in_ring(pad)
    h.check("the pad sits on the left controller, inside the Y palette's ring (Luca)", inside, detail)
    labels = [label for label, _rect in s["keypad"]._keys]
    h.check("its operations are always shown (no ops key), = is Enter, and there is Next",
            all(k in labels for k in ("+", "−", "×", "÷", "(", ")", "Enter", "Next"))
            and "ops" not in labels and "=" not in labels, labels)
    h.check("...and \"= abc\" (VR has its keyboard: a name or a formula goes there)",
            vr_keypad_core.FORMULA in labels, labels)
    key_m = vr_keypad_core.KEY_M * s["keypad"].scale
    h.check("its keys are at least 8 mm (%.1f mm)" % (key_m * 1000), key_m >= 0.008, key_m)
    stays_put([pad, panel], "the number pad and the dialog")
    picture("left-hand", (-0.11, 0.0, 0.0))
    type_on_pad(["1", "2", ".", "5", "Enter"])
    h.wait_for(lambda: tick() or s["returns"], "Enter on the pad is Enter in the field")
    h.check("1 2 . 5 Enter typed 12.5 (the first key replaced the 7)", edit.text() == "12.5" and s["returns"] == ["12.5"],
            (edit.text(), s["returns"]))
    tick()
    h.check("after Enter the pad steps aside", not s["keypad"].visible())
    click(aim_widget(panel, edit))
    h.wait_for(lambda: tick() or s["keypad"].visible(), "a new click on the field brings the pad back")
    lit_keys(s["keypad"], ("1", "2", "Enter", "."), "the number pad")
    type_on_pad(["−", "3"])
    h.wait_for(lambda: tick() or edit.text() == "-3", "− first on the pad: a negative number (-3)")
    type_on_pad(["Next"])
    h.wait_for(lambda: tick() or QtWidgets.QApplication.focusWidget() is edit2,
               "Next on the pad goes to the next value (Tab)")
    h.wait_for(lambda: tick() or s["keypad"].field is edit2, "...and the pad types there")
    type_on_pad(["4", "Enter"])
    h.wait_for(lambda: tick() or s["returns"][-1:] == ["4"], "4 Enter: the next value is 4 (the 1 replaced)")
    h.check("the first value kept its -3", edit.text() == "-3", edit.text())
    dialog.reject()
    h.wait_for(lambda: tick() or not s["keypad"].visible(), "the pad goes when the field goes")


def keypad_fresh():
    """Review (2026-12-12): what the pad typed never comes back. 1 2 typed without Enter, then:
    a button of the dialog pressed (it takes the keyboard, the pad goes), the field clicked
    again: 5 is 5 (it was 125: the pad went on with its 12; and with the field changed meanwhile
    it typed its 12 again first); the trigger pressed on a label of the dialog (the field keeps
    the keyboard, the pad stays): 5 is 5; no press at all, the field greyed until the pad has
    gone and back with the keyboard: 5 is 5. Each case in a field of its own. And a key
    never goes to another widget: with the widget the pad's keys go to gone, the name field that
    has the keyboard gets nothing."""
    import shiboken6

    keypad = s["keypad"]
    dialog = s["fresh_dialog"] = QtWidgets.QDialog()
    dialog.setWindowTitle("VR fresh typing")
    layout = QtWidgets.QVBoxLayout(dialog)
    name = QtWidgets.QLineEdit("Bracket")  # (a name: typed on the keyboard)
    layout.addWidget(name)
    fields = []
    for _ in range(4):
        edit = QtWidgets.QLineEdit("7")
        edit.setValidator(QtGui.QDoubleValidator(edit))
        layout.addWidget(edit)
        fields.append(edit)
    other = QtWidgets.QPushButton("Other")
    layout.addWidget(other)
    label = QtWidgets.QLabel("A label: a press here leaves the keyboard where it is")
    layout.addWidget(label)
    dialog.resize(320, 280)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the fresh-typing dialog becomes a panel")
    panel = popups.panel_for(dialog)

    # a key never goes to another widget: the widget the pad's keys go to is gone (its window
    # closed between two frames) while the name field has the keyboard
    click(aim_widget(panel, name))
    h.wait_for(lambda: tick() or QtWidgets.QApplication.focusWidget() is name, "the name field has the keyboard")
    gone = QtWidgets.QLineEdit()
    shiboken6.delete(gone)
    keypad.target = gone
    keypad.send([("type", "5")])
    for _ in range(3):
        QtWidgets.QApplication.processEvents()
    h.check("its target gone, the pad's key went nowhere (not into the name field)", name.text() == "Bracket",
            name.text())

    def start(what, edit):
        click(aim_widget(panel, edit))
        h.wait_for(lambda: tick() or (QtWidgets.QApplication.focusWidget() is edit and keypad.visible()
                                      and keypad.field is edit), "%s: the pad comes for the field" % what)
        type_on_pad(["1", "2"])
        h.wait_for(lambda: tick() or edit.text() == "12", "%s: 1 2 on the pad, no Enter" % what)

    def five(what, edit):
        type_on_pad(["5"])
        h.wait_for(lambda: tick() or edit.text() not in ("12", "7.5"), "%s: 5 on the pad" % what)
        h.check("%s: 5 replaces what the field holds (5, not 125)" % what, edit.text() == "5", edit.text())

    for edit, changed in ((fields[0], False), (fields[1], True)):
        what = "a button pressed%s" % (", the field changed meanwhile" if changed else "")
        start(what, edit)
        click(aim_widget(panel, other))
        h.wait_for(lambda: tick() or QtWidgets.QApplication.focusWidget() is other, "%s: the button has the keyboard"
                   % what)
        h.wait_for(lambda: tick() or not keypad.visible(), "%s: the pad goes" % what)
        if changed:
            edit.setText("7.5")  # (the app wrote its own value)
        click(aim_widget(panel, edit))
        h.wait_for(lambda: tick() or (keypad.visible() and keypad.field is edit),
                   "%s: the field clicked again, the pad comes back" % what)
        five(what, edit)
    what, edit = "a label pressed", fields[2]
    start(what, edit)
    click(aim_widget(panel, label))
    tick()
    h.check("%s: the field keeps the keyboard, the pad stays" % what,
            QtWidgets.QApplication.focusWidget() is edit and keypad.visible(), QtWidgets.QApplication.focusWidget())
    five(what, edit)
    what, edit = "no press, the field away a while", fields[3]
    start(what, edit)
    edit.setEnabled(False)  # (as a tool's box goes and comes back)
    h.wait_for(lambda: tick() or not keypad.visible(), "%s: the field greyed, the pad goes" % what)
    edit.setEnabled(True)
    edit.setFocus()
    h.wait_for(lambda: tick() or (keypad.visible() and keypad.field is edit), "%s: the field back with the keyboard, "
               "the pad comes back" % what)
    five(what, edit)
    dialog.reject()
    h.wait_for(lambda: tick() or not keypad.visible(), "the dialog closed: the pad goes")


def keypad_value_box():
    from fission180 import taskui

    dialog = s["box_dialog"] = QtWidgets.QDialog()
    dialog.setWindowTitle("VR distance")
    layout = QtWidgets.QVBoxLayout(dialog)
    field = s["field"] = taskui.DistanceField(10.0, "mm")
    layout.addWidget(field.widget)
    dialog.resize(260, 70)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the distance dialog becomes a panel")
    panel = popups.panel_for(dialog)
    click(aim_widget(panel, field.widget))
    h.wait_for(lambda: tick() or s["keypad"].visible(), "the number pad comes for Fission's value box")
    type_on_pad(["1", "2", ".", "5", "Enter"])
    h.wait_for(lambda: tick() or abs(field.value() - 12.5) < 1e-9, "1 2 . 5 Enter sets the value box to 12.5 mm")
    h.check("the value box reads 12.5 mm", abs(field.value() - 12.5) < 1e-9, field.widget.text())
    dialog.reject()
    tick()


def keypad_rename():
    """The VR audit (2026-12-14), item 5: "you can't type words". Renaming the body in the
    browser (its name field, inline_edit) brings VR's text keyboard (vr_keyboard; the round 4 had
    the pad's ABC page here, merged into it: one way to type words), below the left controller,
    its keys 10 mm or more; ⇧ b r a c k e t Enter names it Bracket (⇧: one capital). Picture:
    vr_panels-keyboard.png."""
    from fission180 import browser_ui, vr_keyboard_core

    tree = browser_ui.widget()
    body = s["body"]
    keyboard = s["keyboard"]
    # (VR's context always has the 3D view: with no Fission window the desktop's active one, the
    # keyboard finds the field that has the main window's keyboard through it)
    s["ctx"].view = Gui.ActiveDocument.ActiveView
    item = tree.row(body.Label)
    h.check("the body's row is in the browser", item is not None, tree.labels())
    if item is None:
        return
    tree.rename(item)
    h.wait_for(lambda: getattr(tree, "_renaming", None) is not None, "the body's name field opens")
    field = tree._renaming.field
    h.wait_for(lambda: tick() or (keyboard.visible() and keyboard.field is field),
               "VR's text keyboard comes for the name field")
    h.check("...not the number pad", not (s["keypad"].visible() and s["keypad"].field is field), s["keypad"].field)
    labels = [label for label, _rect in keyboard._keys_now()]
    h.check("a QWERTY with Shift, space, ⌫, Enter and the signs page",
            all(k in labels for k in list("qwertyuiopasdfghjklzxcvbnm") + ["⇧", "space", "⌫", "Enter", "?123"]),
            labels)
    h.check("it sits on the left controller", keyboard.panel.parent == s["ctx"].room.left)
    h.check("its keys are at least 10 mm (%.1f mm)" % (vr_keyboard_core.KEY_M * 1000), vr_keyboard_core.KEY_M >= 0.010)
    picture("keyboard", (0.09, -0.17))
    lit_keys(keyboard, ("q", "w", "space", "p", "g"), "VR's keyboard")
    type_on_keyboard(["⇧", "b", "r", "a", "c", "k", "e", "t"])
    h.wait_for(lambda: tick() or field.text() == "Bracket", "⇧ b r a c k e t on VR's keyboard: the field reads Bracket")
    type_on_keyboard(["Enter"])
    h.wait_for(lambda: tick() or body.Label == "Bracket", "Enter on VR's keyboard: the body is called Bracket")
    h.wait_for(lambda: tick() or not keyboard.visible(), "the name field closed: VR's keyboard goes")


def keypad_password():
    """Review, round 4 (privacy): a password box (the AI chat's API key box, Fission180ChatKey)
    gets VR's text keyboard, whose line shows what the desktop shows (its dots), never the key:
    the headset and Virtual Desktop's stream would show it. k e y typed: the box holds key, the
    keyboard drew none of its letters."""
    from fission180 import vr_keyboard_core

    keyboard = s["keyboard"]
    dialog = s["key_dialog"] = QtWidgets.QDialog()
    dialog.setWindowTitle("VR key")
    layout = QtWidgets.QVBoxLayout(dialog)
    field = QtWidgets.QLineEdit()
    field.setEchoMode(QtWidgets.QLineEdit.Password)
    layout.addWidget(field)
    dialog.resize(260, 70)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the key dialog becomes a panel")
    panel = popups.panel_for(dialog)
    drawn = []
    draw = keyboard._draw
    keyboard._draw = lambda painter, w, h_, line, keys: (drawn.append("".join(line)), draw(painter, w, h_, line, keys))
    try:
        click(aim_widget(panel, field))
        h.wait_for(lambda: tick() or (keyboard.visible() and keyboard.field is field),
                   "VR's keyboard comes for the password box")
        type_on_keyboard(["k", "e", "y"])
        h.wait_for(lambda: tick() or field.text() == "key", "k e y on VR's keyboard: the password box holds key")
        tick()
    finally:
        del keyboard._draw
    h.check("the keyboard drew its line while k e y were typed", len(drawn) >= 2, drawn)
    h.check("the keyboard's line never showed the key's letters", all(not set(t) & set("key") for t in drawn), drawn)
    h.check("...it shows the box's dots", bool(drawn) and drawn[-1] == vr_keyboard_core.mask("key", True), drawn)
    dialog.reject()
    h.wait_for(lambda: tick() or not keyboard.visible(), "the dialog closed: VR's keyboard goes")


def keypad_parameters():
    """The VR audit, item 6: Change Parameters' cells are plain line edits the pad left alone.
    Clicked in VR (and opened, as the second click of a double-click does): the number pad comes
    for an Expression cell (a value box: parameters_complete.is_value_box), 5 0 Enter makes the
    user parameter width 50 mm; and a formula with a name: "= abc" on the pad hands the cell to
    VR's text keyboard (the round 4 had an ABC page on the pad here), w i d t h ?123 / 2 Enter
    makes half =width/2 (25 mm)."""
    from fission180 import parameters, parameters_ui

    doc = App.ActiveDocument
    parameters.add_user(doc, "width", "mm", "40", favorite=False)
    parameters.add_user(doc, "half", "mm", "1", favorite=False)
    dialog = s["params_dialog"] = parameters_ui.ParametersDialog(doc)
    dialog.show()
    popups = s["panels"].windows.popups
    h.wait_for(lambda: tick() or popups.panel_for(dialog) is not None, "the Parameters dialog becomes a panel")
    panel = popups.panel_for(dialog)
    table = dialog.user
    keypad = s["keypad"]
    keyboard = s["keyboard"]

    def value(name):
        rows = [r for r in parameters.user_rows(doc) if r["name"] == name]
        return rows[0]["value"] if rows else None

    def edit_cell(name):
        rows = [r for r in range(table.rowCount()) if table.item(r, 0).data(QtCore.Qt.UserRole) == name]
        item = table.item(rows[0], 2)
        click(aim_widget(panel, table.viewport(), table.visualItemRect(item).center()))
        table.editItem(item)

        def editor():
            focus = QtWidgets.QApplication.focusWidget()
            return focus if isinstance(focus, QtWidgets.QLineEdit) and table.isAncestorOf(focus) else None

        h.wait_for(lambda: tick() or editor() is not None, "%s: the Expression cell's editor is open" % name)
        cell = editor()
        h.wait_for(lambda: tick() or (keypad.visible() and keypad.field is cell), "%s: the pad comes for the cell" % name)
        h.check("%s: ...not VR's keyboard (a value or a formula: the pad, then \"= abc\")" % name,
                keyboard.field is not cell, keyboard.field)
        return cell

    edit_cell("width")
    type_on_pad(["5", "0", "Enter"])
    h.wait_for(lambda: tick() or abs((value("width") or 0) - 50.0) < 1e-6, "5 0 Enter on the pad: width is 50 mm")
    h.wait_for(lambda: tick() or not keypad.visible(), "the cell closed: the pad goes")
    cell = edit_cell("half")
    type_on_pad(["= abc"])
    h.wait_for(lambda: tick() or (keyboard.visible() and keyboard.field is cell and not keypad.visible()),
               "\"= abc\" on the pad: VR's keyboard takes the cell, the pad steps aside")
    type_on_keyboard(["w", "i", "d", "t", "h", "?123", "/", "2"])
    h.wait_for(lambda: tick() or cell.text() == "=width/2", "w i d t h ?123 / 2 on VR's keyboard: the cell reads =width/2")
    type_on_keyboard(["Enter"])
    h.wait_for(lambda: tick() or abs((value("half") or 0) - 25.0) < 1e-6, "Enter: half = width/2 is 25 mm")
    dialog.accept()
    h.wait_for(lambda: tick() or not keypad.visible(), "the dialog closed: the pad goes")


def sketch_dimension_pad():
    """The VR audit, item 1 (BLOCKING): Sketch Dimension's value box (sketch_mode.DimensionEditor,
    over the 3D view: not drawn in VR) never got the pad. A 40 mm line, D on it, the dimension
    placed: the pad comes for its box (number page, the value on its top line), 2 5 Enter makes
    the line 25 mm long."""
    import Part
    from Fission180Tests.gui import sketch_input as si
    from Fission180Tests.gui import sketch_tools_steps as st

    ctx = s["ctx"]
    ctx.view = Gui.ActiveDocument.ActiveView
    st.s["sk"] = sk = h.in_sketch()
    keypad = s["keypad"]
    V = App.Vector
    index = sk.addGeometry(Part.LineSegment(V(-60, -30, 0), V(-20, -30, 0)))
    App.ActiveDocument.recompute()
    h.fit(iso=False)
    si.menu_item("CREATE", "Sketch Dimension")
    h.wait_for(lambda: st.tool_title() == "Sketch Dimension", "Sketch Dimension runs")
    st.click(V(-30, -30, 0))
    st.click(V(-30, -42, 0))
    h.wait_for(lambda: st.session().editor is not None, "the dimension is placed: its value box opens")
    editor = st.session().editor
    h.wait_for(lambda: tick() or (keypad.visible() and keypad.field is editor.edit),
               "the number pad comes for the dimension's value box")
    h.check("...typing into the box (it has the keyboard)", keypad.mode == "field", keypad.mode)
    h.check("...not VR's keyboard (a value box is the pad's)", s["keyboard"].field is not editor.edit,
            s["keyboard"].field)
    type_on_pad(["2", "5"])
    h.wait_for(lambda: tick() or editor.edit.text() == "25", "2 5 on the pad: the box reads 25")
    type_on_pad(["Enter"])
    h.wait_for(lambda: tick() or abs(sk.Geometry[index].length() - 25.0) < 1e-6,
               "Enter on the pad: the line is 25 mm long")
    st.esc()
    h.wait_for(lambda: tick() or st.tool() is None, "Esc ends Sketch Dimension")
    h.wait_for(lambda: tick() or not keypad.visible(), "no box shown: the pad goes")


def close_vr():
    """Review focus 5: VR closed mid-press."""
    from fission180 import vr_panels

    button, mirror = s["button"], s["mirror"]
    clicks = len(s["clicks"])
    mirror.visible = True
    ray = aim_widget(mirror, button)
    tick(ray)
    h.wait_for(lambda: tick(ray, trigger=1.0) or button.isDown(), "the mirrored button is held down by the laser")
    s["panels"].close()
    s["keypad"].close()
    s["keyboard"].close()
    s["panels"].close()  # (twice is fine)
    h.wait_for(lambda: not button.isDown(), "closing VR lets the held button go")
    h.check("...without clicking it", len(s["clicks"]) == clicks, s["clicks"])
    h.check("the file dialog setting is back as it was",
            "DontUseNativeDialog" in App.ParamGet(DIALOG_PARAMS).GetBools()
            and not App.ParamGet(DIALOG_PARAMS).GetBool("DontUseNativeDialog", True))
    h.check("...and Qt's", QtWidgets.QApplication.testAttribute(QtCore.Qt.AA_DontUseNativeDialogs) == s["qt_attribute"])
    h.check("nothing kept for a later start", not App.ParamGet(vr_panels.KEEP_PARAMS).GetBool("DialogKept", False))
    windows = s["panels"].windows
    h.check("the X panel, the screens and the pop-ups are gone", not windows.popups.shown and not windows.x.is_open()
            and not windows.screens.panels())
    h.check("the buttons were never re-parented", s["buttons"].parentWidget() is None)
    mirror.destroy()
    h.check("no panel left", not vr_panels.live(), [p.name for p in vr_panels.live()])
    for name in ("buttons", "grows", "menu", "menu2", "question", "ask", "value_dialog", "box_dialog", "tall", "note_box",
                 "combo_dialog", "other", "fresh_dialog", "params_dialog", "list_window", "key_dialog"):
        widget = s.get(name)
        if widget is not None and vr_panels.alive(widget):
            widget.close()
            widget.deleteLater()


h.run(
    "vr_panels",
    [setup, plain_panel, panel_in_tiles, picture_upright, nearest_wins, press_stays, mirror_buttons, old_picture, changed_dialog, x_panel_opens, x_panel_select,
     x_panel_expand, x_panel_closes, double_click_list, home_screen, message_box, dialogs_side_by_side, combo_list,
     menu_popup, menu_closed_by_3d_press, typing_note, task_panel, keypad_line, keypad_fresh, keypad_value_box,
     keypad_rename, keypad_password, keypad_parameters, extrude_pad, extrude_pad_behind, extrude_negative, sketch_pad_start, sketch_pad_plane,
     sketch_pad_line, rectangle("active", False), rectangle("away", True), sketch_dimension_pad, close_vr],
    paced_by="state",
)
