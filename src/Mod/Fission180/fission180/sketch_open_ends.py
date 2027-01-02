# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where a sketch's outline is open, shown and said.

An outline that is not closed makes no area: nothing is shaded and Extrude has nothing to
take. A beginner sees only that "nothing happens". So:

- in the open sketch, an end that misses another curve by a little (a gap easily taken for
  closed) gets a red ring (sketch_mode.ProfileShading);
- when Extrude or Revolve finds no area at all in the sketches shown, every open end gets a
  red ring (profile_pick.ProfilePicker) and the dialog says what is wrong (why_nothing).

Gaps a hair wide are closed by themselves (sketch_regions.bridges): they get no ring.
"""

from . import sketch_regions, warn
from .i18n import tjoin, tr, trn

RED = (0.92, 0.16, 0.12)
RING_PIXELS = 15
MAX_CURVES = 400  # a larger sketch gets no rings (time)


def open_points(sketch, near_only=False):
    """The sketch's open ends (sketch coordinates), or []."""
    edges = sketch_regions.sketch_edges(sketch)
    if len(edges) > MAX_CURVES:
        return []
    return sketch_regions.open_ends(edges, near_only)


def _ring_marker(coin):
    """FreeCAD's circle of RING_PIXELS: it goes round a sketch point's dot (Coin's own
    largest, 9 pixels, is hidden by the dot)."""
    try:
        import FreeCADGui as Gui

        return int(Gui.getMarkerIndex("CIRCLE_LINE", RING_PIXELS))
    except Exception:
        return coin.SoMarkerSet.CIRCLE_LINE_9_9


class Rings:
    """Red rings of a fixed size on the screen, drawn over everything under `parent`."""

    def __init__(self, parent):
        from pivy import coin

        self.parent = parent
        self.points = []
        self.root = coin.SoAnnotation()
        self.root.setName("Fission180SketchOpenEnds")
        light = coin.SoLightModel()
        light.model = coin.SoLightModel.BASE_COLOR
        self.root.addChild(light)
        color = coin.SoMaterial()  # (its own transparency: the shading's above it is 0.72)
        color.diffuseColor.setValue(*RED)
        color.transparency.setValue(0.0)
        self.root.addChild(color)
        self.coords = coin.SoCoordinate3()
        self.coords.point.setNum(0)
        self.root.addChild(self.coords)
        self.markers = coin.SoMarkerSet()
        self.markers.markerIndex = _ring_marker(coin)
        self.markers.numPoints = 0
        self.root.addChild(self.markers)
        parent.addChild(self.root)

    def show(self, points):
        self.points = [(p.x, p.y, p.z) for p in points]
        self.coords.point.setNum(0)
        if self.points:
            self.coords.point.setValues(0, len(self.points), self.points)
        self.markers.numPoints = len(self.points)


def global_points(sketches):
    """Every open end of the sketches, in design coordinates."""
    found = []
    for sketch in sketches:
        try:
            placement = sketch.getGlobalPlacement()
            found += [placement.multVec(p) for p in open_points(sketch)]
        except Exception as exc:
            warn("open ends of %s: %s" % (getattr(sketch, "Label", "?"), exc))
    return found


def unused(sketches):
    """The sketches no step uses yet (a sweep's path is open on purpose)."""
    found = []
    for sketch in sketches:
        try:
            users = [o for o in sketch.InList if not o.hasExtension("App::GroupExtension")]
            if not users:
                found.append(sketch)
        except Exception:
            continue
    return found


_NO_AREA = {  # what the step does with an area: the whole sentence
    "extrude": lambda name: tr(
        "{sketch} has no closed area to extrude. Close the sketch's outline.", sketch=name
    ),
    "revolve": lambda name: tr(
        "{sketch} has no closed area to revolve. Close the sketch's outline.", sketch=name
    ),
    "loft": lambda name: tr(
        "{sketch} has no closed area to loft. Close the sketch's outline.", sketch=name
    ),
    "sweep": lambda name: tr(
        "{sketch} has no closed area to sweep. Close the sketch's outline.", sketch=name
    ),
}


def no_area(sketch, verb):
    """The refusal of a whole sketch without an area, with where it is open ("at (0, 0.5)"):
    a script or an AI model has no red rings to look at."""
    from .timeline_ops import shown_label

    text = _NO_AREA[verb](shown_label(sketch))
    try:
        points = open_points(sketch)
        if points:
            named = ["(%.6g, %.6g)" % (p.x + 0.0, p.y + 0.0) for p in points[:6]]
            if len(points) > 6:
                named.append("...")
            text = tjoin(" ", [text, tr("It is open at {points}.", points=", ".join(named))])
    except Exception:
        pass
    return text


def why_nothing(sketches, thin=False):
    """Why none of the sketches has an area to pick, in words ("" when one has, or when
    there is no sketch). thin: the dialog has a Thin kind that takes open lines."""
    from . import extrude, text
    from .timeline_ops import shown_label  # (as the browser calls it: "Sketch 1")

    try:
        sketches = [s for s in sketches if extrude.is_sketch(s)]
        if not sketches or any(
            extrude.profile_regions(s) or text.texts_of(s) for s in sketches
        ):
            return ""
        for sketch in sketches:
            count = len(open_points(sketch))
            if count:
                words = trn(
                    "{sketch} has no closed area: its outline is open at the red ring. Edit the sketch and join "
                    "the ends there.",
                    "{sketch} has no closed area: its outline is open at the {n} red rings. Edit the sketch and join "
                    "the ends there.",
                    count,
                    sketch=shown_label(sketch),
                )
                if thin:
                    words = tjoin(" ", [words, tr("(Thin Extrude makes a wall from open lines.)")])
                return words
        for sketch in sketches:
            if sketch_regions.sketch_edges(sketch):
                return (
                    tr("{sketch} has no closed area. Edit the sketch and draw a closed outline.", sketch=shown_label(sketch))
                )
        for sketch in sketches:
            if sketch_regions.sketch_edges(sketch, include_construction=True, projected=False):
                return (
                    tr("{sketch} has only construction lines, and they make no area. Edit the sketch, "
                    "select the lines and press X to make them normal lines.", sketch=shown_label(sketch))
                )
        return tr("{sketch} is empty. Edit the sketch and draw a closed outline.", sketch=shown_label(sketches[0]))
    except Exception as exc:
        warn("no area: %s" % exc)
        return ""
