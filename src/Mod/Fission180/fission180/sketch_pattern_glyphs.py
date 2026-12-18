# SPDX-License-Identifier: LGPL-2.1-or-later
"""The glyph of each sketch pattern and mirror in the open sketch: where it is edited.

Fusion shows a sketch pattern as a glyph in the sketch (Autodesk help "Create a rectangular
sketch pattern": "double-click the Rectangular Pattern glyph next to the original
instance"; for a circular pattern the glyph is at its centre) and opens the pattern's dialog
again on a double-click on it; its right-click menu has Edit Pattern. Fission 180 draws its
own small glyph (its own drawing, not Fusion's artwork) for every pattern the sketch keeps
(sketch_pattern_record) and every older one it recognises:

- Rectangular Pattern: a frame with four small squares, beside the originals' lower left
  corner;
- Circular Pattern: a frame with six dots round a ring, beside the centre point;
- Mirror: a frame with two triangles facing each other across a line, on the mirror line
  beside where the originals' middle is mirrored (off FreeCAD's Symmetric glyphs).

It keeps its size on the screen (GLYPH_PX), is drawn over the sketch in the constraint
glyphs' colour, hides with Show Constraints in the SKETCH PALETTE, and is found by where it
is on the screen (at()): a double-click on it starts the pattern's tool on it
(sketch_mode: SketchSession.glyph_clicked), a right-click offers Edit Pattern
(sketch_marking). A double-click on a copy selects its chain, as on any curve.

Pure shapes in glyph_lines() / anchor() (unit tested); the scene part in PatternGlyphs.
"""

import math

from . import warn

GLYPH_PX = 16.0  # the glyph's side on the screen
GAP_PX = 6.0  # between the glyph and what it stands beside
REACH_PX = 3.0  # a click this far outside the glyph still takes it
POLL_MS = 150


# -- the shapes (no FreeCAD, no Qt) -------------------------------------------------------------
def _square(cx, cy, half):
    return [(cx - half, cy - half), (cx + half, cy - half), (cx + half, cy + half),
            (cx - half, cy + half), (cx - half, cy - half)]


def glyph_lines(kind):
    """The glyph's polylines in a unit square centred on 0 (side 1)."""
    out = [_square(0.0, 0.0, 0.5)]
    if kind == "rectangular":
        for x in (-0.2, 0.2):
            for y in (-0.2, 0.2):
                out.append(_square(x, y, 0.1))
    elif kind == "circular":
        for k in range(6):
            a = math.radians(90.0 + 60.0 * k)
            out.append(_square(0.27 * math.cos(a), 0.27 * math.sin(a), 0.06))
    elif kind == "mirror":
        out.append([(0.0, -0.38), (0.0, 0.38)])
        out.append([(-0.08, -0.25), (-0.36, 0.0), (-0.08, 0.25), (-0.08, -0.25)])
        out.append([(0.08, -0.25), (0.36, 0.0), (0.08, 0.25), (0.08, -0.25)])
    return out


def placed(kind, centre, mm):
    """The glyph's polylines (sketch mm) centred on `centre`, side GLYPH_PX pixels of `mm`
    mm each."""
    size = GLYPH_PX * mm
    return [[(centre[0] + x * size, centre[1] + y * size) for x, y in poly]
            for poly in glyph_lines(kind)]


def anchor(kind, box=None, centre=None, line=None):
    """(base point, offset in pixels) of a pattern's glyph: beside the originals' lower left
    corner (rectangular: box (xmin, ymin, xmax, ymax)), beside the centre point (circular),
    on the mirror line across from the middle of the originals (mirror: line (a, b))."""
    step = GLYPH_PX / 2.0 + GAP_PX
    if kind == "rectangular" and box is not None:
        return (box[0], box[1]), (-step, -step)
    if kind == "circular" and centre is not None:
        return tuple(centre), (step, -step)
    if kind == "mirror" and line is not None and box is not None:
        (ax, ay), (bx, by) = line
        mx, my = (box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0
        dx, dy = bx - ax, by - ay
        n = dx * dx + dy * dy
        if n < 1e-18:
            return (ax, ay), (0.0, 0.0)
        t = ((mx - ax) * dx + (my - ay) * dy) / n
        ux, uy = dx / math.sqrt(n), dy / math.sqrt(n)
        # along the line, off the Symmetric glyphs FreeCAD draws where it crosses the pairs
        return (ax + t * dx, ay + t * dy), (ux * step * 1.6, uy * step * 1.6)
    return None


def centre_of(base, offset, mm):
    return (base[0] + offset[0] * mm, base[1] + offset[1] * mm)


def hit(point, centre, mm):
    """Is the sketch point within the glyph centred on `centre` (or REACH_PX beside it)?"""
    half = (GLYPH_PX / 2.0 + REACH_PX) * mm
    return abs(point[0] - centre[0]) <= half and abs(point[1] - centre[1]) <= half


# -- the patterns of a sketch --------------------------------------------------------------------
def items(sketch):
    """[(index or None, record, kind, base, offset)] of the sketch's patterns that can be
    edited (sketch_pattern_record.editable) and whose originals are still there."""
    from . import sketch_draw
    from . import sketch_pattern_record as records

    out = []
    for index, record in records.editable(sketch):
        try:
            kind = record.get("kind")
            found = records.resolve(sketch, record)
            originals = [g for g in found["objects"] if g is not None]
            if not originals:
                continue
            xs, ys = [], []
            for g in originals:
                for p in sketch_draw.curve_points(sketch, g) or []:
                    xs.append(p[0])
                    ys.append(p[1])
            box = (min(xs), min(ys), max(xs), max(ys)) if xs else None
            centre = line = None
            if kind == "circular":
                ref = record.get("center") or {}
                geo = records.resolve_ref(sketch, ref)
                if geo is None:
                    continue
                if geo == -1 and int(ref.get("pos", 0)) == 1:
                    centre = (0.0, 0.0)
                else:
                    p = sketch.getPoint(geo, int(ref.get("pos", 0)))
                    centre = (p.x, p.y)
            elif kind == "mirror":
                geo = records.resolve_ref(sketch, record.get("line"))
                if geo is None:
                    continue
                from .sketch_mirror_tool import _ends

                line = _ends(sketch, geo)
            where = anchor(kind, box, centre, line)
            if where is None:
                continue
            out.append((index, record, kind, where[0], where[1]))
        except Exception as exc:
            warn("pattern glyphs: %s" % exc)
    return out


class PatternGlyphs:
    """The glyphs of the open sketch (sketch_mode.SketchSession keeps one)."""

    def __init__(self, session):
        from pivy import coin

        from .compat import QtCore

        self.session = session
        self.visible = True
        self.attached = False
        self.found = []  # items() of the sketch as it is
        self.drawn = []  # (index, record, kind, centre) drawn (tests, at())
        self._camera = None
        self.root = coin.SoAnnotation()  # on top, as FreeCAD's constraint icons
        self.root.setName("Fission180SketchPatternGlyphs")
        pick = coin.SoPickStyle()
        pick.style = coin.SoPickStyle.UNPICKABLE
        self.root.addChild(pick)
        self.transform = coin.SoTransform()
        self.root.addChild(self.transform)
        self.color = coin.SoBaseColor()
        self.root.addChild(self.color)
        style = coin.SoDrawStyle()
        style.lineWidth = 1.5
        self.root.addChild(style)
        self.coords = coin.SoCoordinate3()
        self.lines = coin.SoLineSet()
        self.root.addChild(self.coords)
        self.root.addChild(self.lines)
        self._timer = QtCore.QTimer()
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)

    def set_visible(self, on):
        self.visible = bool(on)
        self._draw()

    def update(self):
        """The sketch changed: its patterns are found again and drawn."""
        try:
            self.found = items(self.session.sketch)
        except Exception as exc:
            warn("pattern glyphs: %s" % exc)
            self.found = []
        self._camera = None
        self._draw()

    def _marks(self):
        from .sketch_right_angles import RightAngleMarks

        return RightAngleMarks

    def _px(self):
        return self._marks()._px(self)

    def _camera_key(self):
        return self._marks()._camera_key(self)

    def _view_alive(self):
        return self._marks()._view_alive(self)

    def _colour(self):
        return self._marks()._colour(self)

    def _poll(self):
        try:
            if not self._view_alive():
                self._timer.stop()
                return
            if self._key() != self._camera:
                self._draw()
        except Exception as exc:
            self._timer.stop()
            warn("pattern glyphs: %s" % exc)

    def _busy(self):
        """A tool runs (the glyphs step aside: the edit's own preview shows)."""
        tool = getattr(self.session, "tool", None)
        return tool is not None and bool(getattr(tool, "active", False))

    def _key(self):
        return (self._camera_key(), self._busy())

    def _draw(self):
        try:
            show = self.visible and bool(self.found) and not self._busy()
            polylines, drawn = [], []
            if show:
                mm = self._px()
                for index, record, kind, base, offset in self.found:
                    centre = centre_of(base, offset, mm)
                    polylines += placed(kind, centre, mm)
                    drawn.append((index, record, kind, centre))
            self._camera = self._key()
            self._set(polylines)
            self.drawn = drawn
            if self.found and self.visible and not self._timer.isActive():
                self._timer.start()  # (a tool's end brings them back)
            if polylines:
                place = self.session.sketch.getGlobalPlacement()
                self.transform.translation.setValue(*place.Base)
                self.transform.rotation.setValue(*place.Rotation.Q)
                self.color.rgb.setValue(*self._colour())
                self._attach(True)
                if not self._timer.isActive():
                    self._timer.start()
            else:
                self._attach(False)
                if not (self.found and self.visible):
                    self._timer.stop()
        except Exception as exc:
            warn("pattern glyphs: %s" % exc)

    def _set(self, polylines):
        points, counts = [], []
        for poly in polylines:
            points += [(p[0], p[1], 0.0) for p in poly]
            counts.append(len(poly))
        self.coords.point.setNum(0)
        self.lines.numVertices.setNum(0)
        if points:
            self.coords.point.setValues(0, len(points), points)
            self.lines.numVertices.setValues(0, len(counts), counts)

    def _attach(self, on):
        from .sketch_right_angles import RightAngleMarks

        RightAngleMarks._attach(self, on)

    def at(self, pos):
        """(index, record) of the glyph under widget pixel `pos`, or None."""
        try:
            if not self.drawn:
                return None
            from .sketch_infer import _ViewMap

            session = self.session
            view = _ViewMap(session, session.gl, pos)
            if not view.ok:
                return None
            mm = self._px()
            for index, record, _kind, centre in self.drawn:
                if hit(view.raw, centre, mm):
                    return index, record
        except Exception as exc:
            warn("pattern glyphs: %s" % exc)
        return None

    def remove(self):
        try:
            self._timer.stop()
        except Exception:
            pass
        self.drawn = []
        self._attach(False)
