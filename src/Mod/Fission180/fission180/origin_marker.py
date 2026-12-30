# SPDX-License-Identifier: LGPL-2.1-or-later
"""A joint's origins (the small disc with three axes) drawn with one call to the graphics card each.

FreeCAD's marker (Assembly's SoSwitchMarker) is four SoShapeScales, each with an SoAnnotation, a line
style, a colour, points and a line or the disc: some 75 OpenGL calls for each origin and each eye, here
13. In a big assembly they were most of what a VR picture cost the processor (measured 2026-12-29: lessons.md,
"Quick, and still the same design"), and the headset pays for every call twice (gl4es).

What changes from picture to picture is only an origin's size on the screen. So here an origin has one
SoShapeScale, and under it a separator that keeps its drawing as a list on the graphics card. What it
draws, in which order and in which colours is FreeCAD's, and so are its picking and its highlight: the
picture is the same to the last pixel (Fission180Tests/gui/scenarios/joint_origins.py draws both).

Why the list holds:
- One SoAnnotation, around all of it, as FreeCAD has it. It puts the origin off until the design is drawn;
  there Coin blends the see-through disc on the spot, which does not break a list.
- The disc is not sorted triangle by triangle (SoTransparencyType inside): that looks at the camera, so the
  list would be made anew for every picture. The disc is flat, nothing in it covers anything.
- The separator is each origin's own: Coin keeps two lists in one, and a selected origin draws in another
  colour. What is under it is shared by all origins of the same colours, in every open design, and goes
  with the last of them.

Off: the parameter BaseApp/Preferences/Mod/Fission180, OriginLists = false, for designs opened from then on.
(vr_scene loads this one, and its tests run without FreeCAD: nothing of FreeCAD's is imported up here.)
"""

import weakref

from . import warn

NAME = "Fission180Origin"  # the SoAnnotation of an origin made here (vr_scene takes it as one origin)
DISC = 0.4, 15  # FreeCAD's: radius and corners, in the marker's own units
AXES = ((0.5, 0, 0), (1, 0, 0)), ((0, 0.5, 0), (0, 1, 0)), ((0, 0, 0), (0, 0, 1))
REACH = 1.0  # how far they reach from the centre
_SHARED = weakref.WeakValueDictionary()  # (the three axes' colours, how thick) -> its _Look, while an origin has it


def wanted():
    import FreeCAD as App

    return App.ParamGet("User parameter:BaseApp/Preferences/Mod/Fission180").GetBool("OriginLists", True)


class _Look:
    """The nodes all origins of one look draw. The origins hold it (_SHARED does not), and the scene holds
    the nodes themselves."""

    def __init__(self, node):
        self.node = node


def _look(colours, thick):
    """The _Look for these colours (three (r, g, b))."""
    key = (colours, thick)
    look = _SHARED.get(key)
    if look is None:
        look = _SHARED[key] = _Look(_drawing(colours, thick))
    return look


def _drawing(colours, thick):
    """What an origin draws."""
    import math

    from pivy import coin

    whole = coin.SoGroup()
    plain = coin.SoTransparencyType()
    plain.value = coin.SoTransparencyType.BLEND
    whole.addChild(plain)

    def part(*nodes):
        one = coin.SoSeparator()
        for node in nodes:
            one.addChild(node)
        whole.addChild(one)

    radius, corners = DISC
    filled = coin.SoDrawStyle()
    filled.style = coin.SoDrawStyle.FILLED
    grey = coin.SoMaterial()
    for field in (grey.diffuseColor, grey.ambientColor, grey.specularColor, grey.emissiveColor):
        field.setValue(0.5, 0.5, 0.5)
    grey.transparency.setValue(0.3)
    rim = coin.SoCoordinate3()
    turns = [2.0 * math.pi * i / corners for i in range(corners)]
    rim.point.setValues(0, [(math.cos(turn) * radius, math.sin(turn) * radius, 0) for turn in turns])
    face = coin.SoFaceSet()
    face.numVertices.setValue(corners)
    part(filled, grey, rim, face)
    lines = coin.SoDrawStyle()
    lines.style = coin.SoDrawStyle.LINES
    lines.lineWidth = thick
    for colour, ends in zip(colours, AXES):  # (X, Y, Z: each is drawn over the ones before it)
        painted = coin.SoBaseColor()
        painted.rgb.setValue(*colour)
        points = coin.SoCoordinate3()
        points.point.setValues(0, ends)
        line = coin.SoLineSet()
        line.numVertices.setValue(2)
        part(lines, painted, points, line)
    return whole


def _marker_class():
    from pivy import coin
    from SoSwitchMarker import SoSwitchMarker

    class OriginMarker(SoSwitchMarker):
        """FreeCAD's marker, with its place, picking and switch (its own methods), in fewer nodes."""

        def __init__(self, vobj):
            import FreeCAD as App
            import UtilsAssembly

            coin.SoSwitch.__init__(self)
            self.axis_thickness, self.scaleFactor = 3, 40
            self.app_obj = vobj.Object
            view = App.ParamGet("User parameter:BaseApp/Preferences/View")
            self.colours = [tuple(UtilsAssembly.color_from_unsigned(view.GetUnsigned(name, usual))[:3]) for name, usual in (
                ("AxisXColor", 0xCC333300), ("AxisYColor", 0x33CC3300), ("AxisZColor", 0x3333CC00))]
            self.transform = coin.SoTransform()
            self.pick = coin.SoPickStyle()
            self.setPickableState(True)
            self.kept = coin.SoSeparator()
            self.kept.renderCaching = coin.SoSeparator.ON
            self._paint()
            size = coin.SoType.fromName("SoShapeScale").createInstance()
            size.setPart("shape", self.kept)
            size.scaleFactor = self.scaleFactor
            origin = coin.SoAnnotation()
            origin.setName(NAME)
            for node in (self.transform, self.pick, size):
                origin.addChild(node)
            self.addChild(origin)
            self.whichChild = coin.SO_SWITCH_NONE

        def _paint(self):
            self.look = _look(tuple(self.colours), self.axis_thickness)
            self.kept.removeAllChildren()
            self.kept.addChild(self.look.node)

        def onChanged(self, vp, prop):
            names = ("color_X_axis", "color_Y_axis", "color_Z_axis")
            if prop in names:
                self.colours[names.index(prop)] = tuple(vp.getPropertyByName(prop)[:3])
                self._paint()

    return OriginMarker


def attach(proxy, vobj):
    """What FreeCAD's ViewProviderJoint.attach does, with the markers of this module; False: it is to
    do it itself (switched off, or this one did not work: nothing was added to `vobj` then)."""
    if not wanted():
        return False
    try:
        from pivy import coin

        make = _STATE["class"] = _STATE["class"] or _marker_class()
        markers = [make(vobj) for _ in range(3)]
        mode = coin.SoType.fromName("SoFCSelection").createInstance()
        for marker in markers:
            mode.addChild(marker)
    except Exception as exc:
        if not _STATE["told"]:
            _STATE["told"] = True
            warn("a joint's origins are drawn FreeCAD's way: %s" % exc)
        return False
    proxy.app_obj = vobj.Object
    proxy.switch_JCS1, proxy.switch_JCS2, proxy.switch_JCS_preview = markers
    proxy.display_mode = mode
    vobj.addDisplayMode(mode, "Wireframe")
    return True


_STATE = {"class": None, "told": False}
