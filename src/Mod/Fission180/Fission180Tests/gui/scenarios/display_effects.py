# SPDX-License-Identifier: LGPL-2.1-or-later
"""Navigation bar > Display Settings > Environment and Effects with real clicks: what they do to
the picture, measured on it, and that nothing is left when they are off.

The parts: a grey plate 80 x 60 x 6 at the origin, a red block 10 x 30 x 30 on it at
(40, 15, 6). By hand:

  Object Shadow   Under Theme the light falls along (-0.45, 0.55, -1). The block's top is 30 above
                  the plate, so its shadow reaches 0.45 * 30 = 13.5 to the left of x = 40: the
                  plate is dark at (33, 30) and lit at (20, 30) and (60, 30). The plate faces the
                  light at 1 / |(-0.45, 0.55, -1)| = 0.815, times 1.6 is over 1: the whole
                  strength, 0.45, is taken off, so 0.55 of the colour is left.
  Ground Reflection  The block's face y = 15 mirrored in the ground z = 0 has the point (45, 15, -25).
                  Seen along (-1, 1, -1) it shows on the ground at (70, -10), clear of the plate;
                  at the plate's edge y = 0 that line is 10 deep, under the plate's own mirror
                  image (6 deep).
  Environments    Warm Light makes the grey plate more red than blue, Cool Light the other way
                  round; Theme brings back every pixel.
"""

import os

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtGui

from Fission180Tests.gui import analysis_steps as a
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import nav_input as n

V = App.Vector
DS = "Display Settings"
st = {}
DARK, LIT, LEFT = V(33, 30, 6), V(62, 30, 6), V(12, 30, 6)
FOOT, FAR = V(51.5, 30, 6), V(74, 30, 6)
MIRRORED = V(70, -10, 0)


def ui():
    from fission180 import display_ui

    return display_ui


def fx():
    from fission180 import view_effects

    return view_effects


def outer():
    return h.view().getViewer().getSoRenderManager().getSceneGraph().getNumChildren()


def shade(point):
    return sum(a.color_at(point))


def looking(turn):
    getattr(h.view(), turn)()
    h.fit(iso=False)
    h.view_drawn()


def attached():
    return fx().state(h.view())




def pick(label, name=None, value=True):
    """A step that chooses a menu entry, over when the setting has it."""

    def run():
        n.choose(DS, label)

    run.__name__ = "choose_%s" % label.lower().replace(" ", "_").replace("-", "_")
    if name is not None:
        run.done = lambda: ui().get(name) == value
        run.done_what = "%s is %s" % (label, value)
    return run


# -- the parts -----------------------------------------------------------------------------------
def parts():
    doc = App.newDocument("Effects")
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 80, 60, 6
    block = doc.addObject("Part::Box", "Block")
    block.Length, block.Width, block.Height = 10, 30, 30
    block.Placement.Base = V(40, 15, 6)
    block.ViewObject.ShapeColor = (0.8, 0.1, 0.1)
    doc.recompute()


def before():
    looking("viewTop")
    st["outer"] = outer()
    st["inner"] = h.view().getSceneGraph().getNumChildren()
    st["dark"], st["lit"], st["left"] = shade(DARK), shade(LIT), shade(LEFT)
    h.check("without effects the plate is one colour", st["dark"] == st["lit"] == st["left"], st)
    h.check("nothing is attached to the view", not attached()["effects"], attached())
    st["base"] = a.color_at(LIT)


# -- Object Shadow --------------------------------------------------------------------------------
def shadow():
    h.view_drawn()
    h.check("Object Shadow ticked", n.entry_state(DS, "Object Shadow") == (True, True))
    h.check("it can be drawn here", attached()["effects"] and not fx().refused(), fx().refused())
    ratio = shade(DARK) / float(st["dark"])
    h.check("the shadow leaves 0.55 of the plate's colour", abs(ratio - 0.55) < 0.05, ratio)
    for name, point in (("right of the block", LIT), ("past the shadow", LEFT)):
        h.check("lit %s as before" % name, abs(shade(point) - st["lit"]) <= 6, shade(point))
    h.check(
        "the design's own scene is untouched (VR and exports read it)",
        h.view().getSceneGraph().getNumChildren() == st["inner"],
    )
    h.shot("1-object-shadow")
    st["drawn"] = attached()["shadows_drawn"]
    looking("viewIsometric")
    h.check(
        "turning the view draws no new shadow picture", attached()["shadows_drawn"] == st["drawn"]
    )
    looking("viewTop")


def moved():
    """The block moved 20 to the right takes its shadow along."""
    App.ActiveDocument.Block.Placement.Base = V(60, 15, 6)
    App.ActiveDocument.recompute()


def moved_done():
    h.view_drawn()
    h.check("the old place is lit again", abs(shade(DARK) - st["lit"]) <= 6, shade(DARK))
    ratio = shade(V(53, 30, 6)) / float(st["dark"])
    h.check("the shadow went along", abs(ratio - 0.55) < 0.05, ratio)
    App.ActiveDocument.Block.Placement.Base = V(40, 15, 6)
    App.ActiveDocument.recompute()


def hidden():
    App.ActiveDocument.Block.ViewObject.Visibility = False


def hidden_done():
    h.view_drawn()
    h.check("a hidden body casts none", abs(shade(DARK) - st["lit"]) <= 6, shade(DARK))
    App.ActiveDocument.Block.ViewObject.Visibility = True


def picture():
    """Capture Image shows it too; FreeCAD's own preview picture stays plain."""
    from fission180 import capture_ui

    h.view_drawn()
    folder = os.environ.get("FISSION180_SMOKE_OUT") or App.getUserAppDataDir()
    size = h.gl_widget()
    found = {}
    for name in ("with", "plain"):
        path = os.path.join(folder, "display_effects-saved-%s.png" % name)
        w, t = size.width(), size.height()
        if name == "with":
            capture_ui.save(path, w, t, view=h.view())
        else:
            h.view().saveImage(path, w, t, "Current")
        image = QtGui.QImage(path)
        found[name] = []
        for point in (DARK, LIT):
            p = h.screen_point(point)
            c = image.pixelColor(p.x(), p.y())
            found[name].append(c.red() + c.green() + c.blue())
    ratio = found["with"][0] / float(found["with"][1])
    h.check("Capture Image has the shadow", abs(ratio - 0.55) < 0.05, found)
    h.check("a plain picture has none", found["plain"][0] == found["plain"][1], found)
    h.view_drawn()
    h.check("the view still draws it", shade(DARK) < 0.65 * st["lit"], shade(DARK))


def picked():
    """A selected face still shows its colour under the effects."""
    Gui.Selection.addSelection(App.ActiveDocument.Name, "Plate", "Face6")
    h.view_drawn()
    chosen = a.color_at(LIT)
    h.check("the selected face is coloured", chosen != st["base"], (chosen, st["base"]))
    ratio = shade(DARK) / float(sum(chosen))
    h.check("and in shadow where it was", abs(ratio - 0.55) < 0.07, ratio)
    Gui.Selection.clearSelection()


def shadow_off():
    h.view_drawn()
    h.check("nothing is attached any more", not attached()["effects"] and outer() == st["outer"])
    h.check("the plate as it was", shade(DARK) == st["dark"], (shade(DARK), st["dark"]))
    looking("viewIsometric")
    st["foot"], st["far"] = shade(FOOT), shade(FAR)


# -- Ambient Occlusion ------------------------------------------------------------------------------
def occlusion():
    h.view_drawn()
    foot, far = shade(FOOT) / float(st["foot"]), shade(FAR) / float(st["far"])
    h.check("the corner at the block's foot is darker", foot < 0.93, foot)
    h.check("the open plate is not", far > 0.98, far)
    h.shot("2-ambient-occlusion")


# -- Ground Reflection --------------------------------------------------------------------------------
def reflection_before():
    ui().put("GroundPlane", True)
    ui().apply_all()


reflection_before.done = lambda: App.ActiveDocument.Name in ui()._STATE["nodes"]
reflection_before.done_what = "the ground plane is drawn"


def ground_plain():
    h.view_drawn()
    st["ground"] = a.color_at(MIRRORED)
    ui().put("GroundPlane", False)
    ui().apply_all()


ground_plain.done = lambda: App.ActiveDocument.Name not in ui()._STATE["nodes"]
ground_plain.done_what = "the ground plane is gone"


def reflection():
    h.view_drawn()
    h.check("the ground plane came with it", ui().get("GroundPlane"))
    r, g, b = a.color_at(MIRRORED)
    r0, g0, b0 = st["ground"]
    h.check(
        "the red block shows in the ground", (r - g) - (r0 - g0) > 12, ((r, g, b), st["ground"])
    )
    h.shot("3-reflection")
    camera = h.view().getCameraNode()
    st["camera"] = camera.position.getValue().getValue()


def from_below():
    looking("viewBottom")
    h.check("seen from below there is no reflection", not attached_mirror())
    looking("viewIsometric")


def attached_mirror():
    look = fx().look_of(h.view(), make=False)
    return bool(look and look.painter and look.painter.mirrored)


def plane_off():
    h.check("Ground Plane off: no reflection", n.entry_state(DS, "Ground Reflection") == (True, False))
    ui().put("GroundReflection", False)


# -- Anti-Aliasing ---------------------------------------------------------------------------------
def tones():
    """How many different colours lie across the block's slanted top edge."""
    from PySide import QtWidgets

    gl = h.gl_widget()
    p = gl.mapToGlobal(h.screen_point(V(50, 30, 36)))
    image = QtWidgets.QApplication.primaryScreen().grabWindow(0).toImage()
    return len({image.pixel(p.x() + x, p.y() + y) for x in range(-20, 21) for y in range(-20, 21)})


def smooth_before():
    h.view_drawn()
    st["tones"] = tones()


def smooth():
    h.view_drawn()
    h.check("Anti-Aliasing ticked", n.entry_state(DS, "Anti-Aliasing") == (True, True))
    h.check("at once, in the view that is open", tones() > 2 * st["tones"], (tones(), st["tones"]))
    h.shot("4-anti-aliasing")


def preference():
    """Preferences > Graphics > Anti-aliasing is the same setting, and works at once too."""
    from fission180 import preferences_ui

    h.view_drawn()
    h.check("off: the steps are back", tones() == st["tones"], (tones(), st["tones"]))
    h.check("no restart asked", preferences_ui.save({"anti_aliasing": 4}) == [])
    h.settle()
    h.view_drawn()
    h.check("8x from Preferences: smooth, and ticked in the menu",
            tones() > 2 * st["tones"] and ui().anti_aliasing_on(), tones())
    preferences_ui.save({"anti_aliasing": 0})


def jagged():
    h.view_drawn()
    h.check("off again: the steps are back", tones() == st["tones"], (tones(), st["tones"]))
    h.check("nothing attached", not attached()["effects"] and outer() == st["outer"])


# -- environments -------------------------------------------------------------------------------------
def warm():
    h.view_drawn()
    r, _g, b = a.color_at(FAR)
    h.check("Warm Light: the grey plate is warm", r > b * 1.08, (r, b))
    h.check("three lamps of its own", attached()["lights"] == 3, attached())
    h.shot("5-warm-light")


def cool():
    h.view_drawn()
    r, _g, b = a.color_at(FAR)
    h.check("Cool Light: it is cool", b > r * 1.04, (r, b))


def sharp():
    """The lamps stand still in the design: a face keeps its light when the view turns."""
    h.view_drawn()
    side = V(50, 30, 20)  # on the face x = 50, seen from two corners
    st["side"] = shade(side)
    camera = h.view().getCameraNode()
    from pivy import coin

    at, turn = camera.position.getValue().getValue(), coin.SbRotation(coin.SbVec3f(0, 0, 1), 1.5707963)
    camera.orientation.setValue(camera.orientation.getValue() * turn)
    camera.position.setValue(turn.multVec(coin.SbVec3f(*at)))
    h.fit(iso=False)
    h.view_drawn()
    now = shade(side)
    h.check("the face is lit alike from the other corner", abs(now - st["side"]) < 0.3 * st["side"], (now, st["side"]))
    looking("viewIsometric")


def theme():
    h.view_drawn()
    h.check("Theme: FreeCAD's lamps are back", outer() == st["outer"] and not attached()["lights"])
    looking("viewTop")
    h.check("and every colour", a.color_at(LIT) == st["base"], (a.color_at(LIT), st["base"]))


# -- a weak graphics card -----------------------------------------------------------------------------
def weak():
    from fission180 import lighting_core

    st["slow"] = lighting_core.SLOW_MS
    lighting_core.SLOW_MS = 0.0  # every card is too slow
    for _i in range(3):
        h.view_drawn()
    h.check("at rest the shadow is drawn", shade(DARK) < 0.65 * st["lit"], shade(DARK))
    look = fx().look_of(h.view(), make=False)
    camera = h.view().getCameraNode()
    x, y, z = camera.position.getValue().getValue()
    camera.position.setValue(x + 0.5, y, z)
    h.view_drawn()
    st["skipped"] = look.skipped


def weak_moving():
    h.check("while the view moves it is left out", st["skipped"] > 0, st["skipped"])
    h.wait_for(lambda: shade(DARK) < 0.65 * st["lit"], "the shadow to come back at rest")
    from fission180 import lighting_core

    lighting_core.SLOW_MS = st["slow"]


# -- styles ------------------------------------------------------------------------------------------
def wire():
    h.view_drawn()
    h.check("Wireframe has no shadows to draw", not attached()["effects"], attached())


def off():
    ui().reset()


off.done = lambda: not attached()["effects"]
off.done_what = "everything is off"


def closed():
    App.closeDocument(App.ActiveDocument.Name)


closed.done = lambda: not fx()._BODIES and not fx()._STATE["views"]
closed.done_what = "a closed design leaves nothing behind"


def calm():
    h.check("no view is held", not fx()._STATE["views"])


moved.done = hidden.done = lambda: True

h.run(
    "display_effects",
    [
        parts,
        before,
        pick("Object Shadow", "ObjectShadow"),
        shadow,
        moved,
        moved_done,
        hidden,
        hidden_done,
        picture,
        picked,
        pick("Object Shadow", "ObjectShadow", False),
        shadow_off,
        pick("Ambient Occlusion", "AmbientOcclusion"),
        occlusion,
        pick("Ambient Occlusion", "AmbientOcclusion", False),
        reflection_before,
        ground_plain,
        pick("Ground Reflection", "GroundReflection"),
        reflection,
        from_below,
        pick("Ground Plane", "GroundPlane", False),
        plane_off,
        smooth_before,
        pick("Anti-Aliasing"),
        smooth,
        pick("Anti-Aliasing"),
        preference,
        jagged,
        pick("Warm Light", "Environment", "Warm Light"),
        warm,
        pick("Cool Light", "Environment", "Cool Light"),
        cool,
        pick("Sharp Highlights", "Environment", "Sharp Highlights"),
        sharp,
        pick("Theme", "Environment", "Theme"),
        theme,
        pick("Object Shadow", "ObjectShadow"),
        weak,
        weak_moving,
        pick("Wireframe", "VisualStyle", "Wireframe"),
        wire,
        off,
        closed,
        calm,
    ],
    paced_by="state",
)
