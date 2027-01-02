# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a finished sketch shows in the 3D view (Fusion: right-click a sketch in the browser >
Show Profile, Show Dimensions). Both are kept with the sketch in the file, and like showing and
hiding they are no undo step.

- Show Profile: the light blue shading of its closed areas (on in a new sketch).
- Show Dimensions: its dimensions, drawn where the sketch has them, also while it is not being
  edited (off in a new sketch); they follow when a value changes. An open sketch shows them
  itself."""

import math
import re

import FreeCAD as App

from . import log, warn

SHADE = 50  # FreeCAD's own transparency of a sketch's areas
DIMS = "Fission180ShowDimensions"  # on the sketch's view object
NODE = "Fission180SketchDimensions"
SKETCH = "Sketcher::SketchObject"
KINDS = {
    "Distance": "DISTANCE",
    "DistanceX": "DISTANCEX",
    "DistanceY": "DISTANCEY",
    "Radius": "RADIUS",
    "Diameter": "DIAMETER",
    "Angle": "ANGLE",
}
COLOR = (0.85, 0.89, 0.94)
TEXT_SIZE = 12
_STATE = {"watch": None}


# -- Show Profile ----------------------------------------------------------------------------------
def profile_shown(sketch):
    try:
        return sketch.ViewObject.Transparency < 100
    except Exception:
        return True


def toggle_profile(sketch):
    on = not profile_shown(sketch)
    sketch.ViewObject.Transparency = SHADE if on else 100
    log("%s: profile shading %s" % (sketch.Label, "on" if on else "off"))
    return on


# -- Show Dimensions -------------------------------------------------------------------------------
def dimensions_shown(sketch):
    return bool(getattr(sketch.ViewObject, DIMS, False))


def toggle_dimensions(sketch):
    view = sketch.ViewObject
    if DIMS not in view.PropertiesList:
        view.addProperty(
            "App::PropertyBool", DIMS, "Fission180", "Show the dimensions of the finished sketch"
        )
        view.setEditorMode(DIMS, 2)
    on = not bool(getattr(view, DIMS))
    setattr(view, DIMS, on)
    if on and not view.Visibility:
        view.Visibility = True  # (Fusion: the sketch has to be shown)
    draw(sketch)
    log("%s: dimensions %s" % (sketch.Label, "shown" if on else "hidden"))
    return on


def _text(constraint):
    """The value as the sketch shows it, in the design's units; a reference one in brackets."""
    kind = constraint.Type
    if kind == "Angle":
        quantity = App.Units.Quantity(math.degrees(constraint.Value), App.Units.Angle)
    else:
        quantity = App.Units.Quantity(constraint.Value, App.Units.Length)
    form = quantity.Format
    form["Precision"] = 4
    quantity.Format = form
    text = re.sub(
        r"(\d+)(\.\d*?)0+(?=\D|$)",
        lambda m: m.group(1) + m.group(2).rstrip("."),
        quantity.UserString,
    )
    if kind == "Radius":
        text = "R" + text
    elif kind == "Diameter":
        text = "\u2300" + text
    return text if constraint.Driving else "(%s)" % text


def _curve(sketch, index):
    return sketch.Geometry[index] if index >= 0 else sketch.ExternalGeo[-index - 1]


def _foot(line, point):
    """The point of the (endless) line under `point`."""
    start, end = App.Vector(line.StartPoint), App.Vector(line.EndPoint)
    along = end - start
    if along.Length < 1e-12:
        return start
    along.normalize()
    return start + along * (point - start).dot(along)


def _ends(sketch, c):
    """The two points a length dimension is drawn between."""
    if c.Second == -2000:  # one line, or a point to the origin
        if c.FirstPos == 0:
            line = _curve(sketch, c.First)
            return App.Vector(line.StartPoint), App.Vector(line.EndPoint)
        return App.Vector(0, 0, 0), sketch.getPoint(c.First, c.FirstPos)
    if c.FirstPos and c.SecondPos:
        return sketch.getPoint(c.First, c.FirstPos), sketch.getPoint(c.Second, c.SecondPos)
    first, second = (c.First, c.FirstPos), (c.Second, c.SecondPos)
    if not first[1]:
        first, second = second, first
    if first[1]:  # a point and a line, circle or arc
        point, other = sketch.getPoint(*first), _curve(sketch, second[0])
        if hasattr(other, "StartPoint") and not hasattr(other, "Radius"):
            return point, _foot(other, point)
        return point, _towards(other, point)
    a, b = _curve(sketch, c.First), _curve(sketch, c.Second)
    if hasattr(a, "Radius") and hasattr(b, "Radius"):
        return _towards(a, App.Vector(b.Center)), _towards(b, App.Vector(a.Center))
    raise ValueError("no two points")  # no-tr


def _towards(circle, point):
    way = App.Vector(point) - App.Vector(circle.Center)
    way = way.normalize() if way.Length > 1e-9 else App.Vector(1, 0, 0)
    return App.Vector(circle.Center) + way * circle.Radius


def _angle(sketch, c):
    """(corner, start angle, opening) of an angle dimension, in radians."""
    if c.Second == -2000:
        line = _curve(sketch, c.First)
        if hasattr(line, "Center"):  # the opening of an arc
            return App.Vector(line.Center), line.FirstParameter, c.Value
        return App.Vector(line.StartPoint), 0.0, c.Value
    ways, lines = [], []
    for index, pos in ((c.First, c.FirstPos), (c.Second, c.SecondPos)):
        line = _curve(sketch, index)
        a, b = App.Vector(line.StartPoint), App.Vector(line.EndPoint)
        ways.append((a - b) if pos == 2 else (b - a))
        lines.append((a, b - a))
    (p, u), (q, v) = lines
    cross = u.x * v.y - u.y * v.x
    if abs(cross) < 1e-12:
        raise ValueError("parallel lines")  # no-tr
    k = ((q - p).x * v.y - (q - p).y * v.x) / cross
    start = math.atan2(ways[0].y, ways[0].x)
    return p + u * k, start, c.Value


def labels(sketch):
    """[(kind, text, points, numbers)] of what is drawn: SoDatumLabel's own fields, as FreeCAD's
    sketch fills them. A dimension that cannot be placed is left out."""
    found = []
    for c in sketch.Constraints:
        if c.Type not in KINDS or not c.IsActive:
            continue
        try:
            far, along = c.LabelDistance, c.LabelPosition
            if c.Type == "Angle":
                corner, start, opening = _angle(sketch, c)
                points, numbers = [corner], [far, start, opening]
            elif c.Type in ("Radius", "Diameter"):
                circle = _curve(sketch, c.First)
                centre = App.Vector(circle.Center)
                angle = along if abs(along) < 10 else 0.0
                out = App.Vector(math.cos(angle), math.sin(angle), 0) * circle.Radius
                points = [centre - out if c.Type == "Diameter" else centre, centre + out]
                numbers = [far, along, 0.0]
            else:
                points, numbers = list(_ends(sketch, c)), [far, along, 0.0]
            found.append((KINDS[c.Type], _text(c), points, numbers))
        except Exception:
            continue
    return found


def _label_node(kind, text, points, numbers):
    """FreeCAD's own dimension label (SoDatumLabel, as in an open sketch). An angle's opening is
    the one number it does not let Python set: its arc and text are drawn here."""
    from pivy import coin

    if kind == "ANGLE":
        return _angle_node(text, points[0], *numbers)
    node = coin.SoType.fromName("SoDatumLabel").createInstance()
    values = {
        "string": '"%s"' % text.replace("\\", "").replace('"', "''"),
        "datumtype": kind,
        "pnts": "[ %s ]" % ", ".join("%.9g %.9g %.9g" % (p.x, p.y, p.z) for p in points),
        "param1": "%.9g" % numbers[0],
        "param2": "%.9g" % numbers[1],
        "textColor": "%g %g %g" % COLOR,
        "size": "%d" % TEXT_SIZE,
    }
    for field, value in values.items():
        node.getField(field).set(value)
    return node


def _angle_node(text, corner, far, start, opening):
    from pivy import coin

    radius = 2.0 * far  # (as FreeCAD's label)
    count = max(8, int(abs(opening) * 16))

    def at(turn):
        return (corner.x + radius * math.cos(turn), corner.y + radius * math.sin(turn), 0.0)

    node = coin.SoSeparator()
    color = coin.SoBaseColor()
    color.rgb = COLOR
    line = coin.SoLineSet()
    points = coin.SoCoordinate3()
    points.point.setValues(0, count + 1, [at(start + opening * i / count) for i in range(count + 1)])
    place = coin.SoTranslation()
    place.translation = at(start + opening / 2.0)
    style = coin.SoDrawStyle()
    style.style = coin.SoDrawStyle.LINES
    style.lineWidth = 1
    font = coin.SoFont()
    font.name = "sans"
    font.size = TEXT_SIZE
    label = coin.SoText2()
    label.string = text
    label.justification = coin.SoText2.CENTER
    for part in (color, style, points, line, place, font, label):
        node.addChild(part)
    return node


def _modes(sketch):
    """The groups the sketch's display modes draw (nothing in them shows while it is hidden)."""
    from pivy import coin

    root = sketch.ViewObject.RootNode
    for i in range(root.getNumChildren()):
        child = root.getChild(i)
        if child.isOfType(coin.SoSwitch.getClassTypeId()):
            return [child.getChild(j) for j in range(child.getNumChildren())]
    return []


def draw(sketch):
    """Draw the sketch's dimensions again, or take them away when they are off."""
    try:
        from pivy import coin

        groups = _modes(sketch)
        for group in groups:
            for i in reversed(range(group.getNumChildren())):
                if str(group.getChild(i).getName()) == NODE:
                    group.removeChild(i)
        if not dimensions_shown(sketch):
            return 0
        node = coin.SoSeparator()
        node.setName(NODE)
        style = coin.SoPickStyle()
        style.style = coin.SoPickStyle.UNPICKABLE  # (a click goes to the sketch or the part)
        node.addChild(style)
        drawn = 0
        for label in labels(sketch):
            made = _label_node(*label)
            if made is not None:
                node.addChild(made)
                drawn += 1
        for group in groups:
            group.addChild(node)
        return drawn
    except Exception as exc:
        warn("%s: its dimensions are not shown: %s" % (sketch.Label, exc))
        return 0


class _Watch:
    """Draws the dimensions again when the sketch was worked out again."""

    def slotRecomputedObject(self, obj):
        try:
            if obj.TypeId == SKETCH and obj.ViewObject is not None and dimensions_shown(obj):
                draw(obj)
        except Exception:
            pass


def on_opened(doc, among=None):
    for obj in doc.Objects if among is None else among:
        if obj.TypeId == SKETCH and obj.ViewObject is not None and dimensions_shown(obj):
            draw(obj)


def install():
    """Once, at the start of Fission 180's interface."""
    if _STATE["watch"] is None:
        from . import doc_opened

        _STATE["watch"] = _Watch()
        App.addDocumentObserver(_STATE["watch"])
        doc_opened.on_opened(on_opened)
        doc_opened.on_copied(on_opened)
