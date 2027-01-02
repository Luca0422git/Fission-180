# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the shape words of the Code step do, on FreeCAD's Part (spec: docs/fission180/dev/briefs/track-g.md;
the words and their arguments: code_words.py; who calls them: code_lang.py).

A Thing is one shape of a program: a solid, a flat shape or a path. It never changes. Joins and cuts are
kept as a list until something asks for the shape: a hundred `part = part - hole` in a loop are one boolean.
Lengths come in as mm, angles as degrees, points as (x, y, z), all checked by the binder. What cannot be
made is a CodeError in plain words; nothing is swapped for something that works.

No Qt. Part is imported where it is used.
"""

import difflib
import math

from . import code_words as words
from .code_lang import SHAPE_KINDS, Arc, CodeError
from .code_parts import Parts
from .i18n import Text, tfmt, tr, trn

TOL = 1e-6  # mm: two points nearer than this are one
AT = 1e-5  # mm: "on top", "z=10"
TOO_THICK = tr(".sweep: the shape is too thick for a bend of the path. Use a larger round, or a thinner shape.")
THROUGH = (tr(".sweep: the part runs through itself, where the path crosses itself or bends more sharply than the shape is "
           "thick. Use a larger round or a thinner shape, or sweep the path in two pieces and join them."))

SIDES = 3000  # of one outline: the kernel's check of a face takes the square of it (6,000: 5 s, and 17 s extruded)
AT_ONCE = 500  # faces in one calculation in the window's process: about 4 s on a computer
TOGETHER = 8  # so many shapes are joined or cut in one go whether they meet or not
FONTS = {("plain", False): "DejaVuSans.ttf", ("plain", True): "DejaVuSans.ttf",
         ("tech", False): "ChakraPetch-Regular.ttf", ("tech", True): "ChakraPetch-Bold.ttf"}


class Thing:
    """One shape of the program. `frame`: where a flat shape's (0, 0) and its up are now (a Placement)."""

    __slots__ = ("kind", "_shape", "_sign", "_more", "frame", "clean", "pitch")

    room = None  # (Shapes._heavy, in the window's process)

    def __init__(self, kind, shape, frame=None, sign="", more=(), clean=True, pitch=0.0):
        self.kind, self._shape, self.frame = kind, shape, frame
        self.pitch = pitch  # of a coil's path (its axis: the frame's z), else 0
        self._sign, self._more = sign, tuple(more)  # still to be joined to / cut from _shape
        self.clean = clean  # no faces left split by a boolean

    @property
    def words(self):
        return SHAPE_KINDS[self.kind]

    def shape(self):
        if self._more:
            if self.room is not None:
                self.room(sum(one.countSubElements("Face") for one in (self._shape,) + self._more))
            made = _boolean(self._sign, self._shape, list(self._more), self.kind)
            self._shape, self._sign, self._more, self.clean = made, "", (), False
        return self._shape

    def whole(self):
        """The shape with the faces a boolean left split merged again."""
        shape = self.shape()
        if not self.clean:
            self._shape = shape = refined(shape)
            self.clean = True
        return shape

    def pieces(self):
        """Shapes that joined are this one, without joining them yet."""
        if self._sign == "+":
            return [self._shape] + list(self._more)
        return [self.shape()]


def refined(shape):
    from . import merge_faces

    try:
        found = merge_faces.refined(shape)
        # (merging can break a sound shape: a stretched ball joined to a cut plate was refused as damaged)
        return found if not found.isNull() and (found.isValid() or not shape.isValid()) else shape
    except Exception:
        return shape


def _empty(shape, kind):
    if shape is None or shape.isNull():
        return True
    if kind == "solid":
        return not shape.Solids or shape.Volume < 1e-9
    return not shape.Faces or shape.Area < 1e-9


def _union(shapes):
    """All the shapes as few as they can be, joined: a list of one, or of a few that may meet.

    The kernel joins many shapes that are apart in one go, much faster than one by one. A hundred that all run
    through each other it cannot (it works out where each meets each: minutes, gigabytes and a crash). So first
    groups whose members do not reach into each other, then the groups two and two, their split faces merged at
    once: they would slow every next join down (60 crossing bars: 5 s, without it 32 s)."""
    if len(shapes) <= TOGETHER:
        return shapes
    import numpy

    boxes = [shape.BoundBox for shape in shapes]
    low = numpy.array([(b.XMin, b.YMin, b.ZMin) for b in boxes]) + AT
    high = numpy.array([(b.XMax, b.YMax, b.ZMax) for b in boxes]) - AT
    group = numpy.zeros(len(shapes), dtype=int)
    for i in range(1, len(shapes)):
        meets = numpy.all((low[:i] < high[i]) & (high[:i] > low[i]), axis=1)
        taken = set(group[:i][meets].tolist())
        while group[i] in taken:
            group[i] += 1
    if not group.any():
        return shapes
    parts = []
    for number in range(group.max() + 1):
        some = [shapes[i] for i in numpy.flatnonzero(group == number)]
        parts.append(some[0].fuse(some[1:]) if len(some) > 1 else some[0])
    while len(parts) > 1:
        parts = [refined(parts[i].fuse(parts[i + 1])) if i + 1 < len(parts) else parts[i]
                 for i in range(0, len(parts), 2)]
    return parts


ONE_BY_ONE = 60  # so many pieces at most are joined one after the other: each takes its time
PROBES = 12000  # points times faces looked at for each join or cut: about half a second of a big one, nothing of a small one


def _probes(shape, count):
    """Points a hair inside the shape, spread round its faces (a cylinder's at six places round it)."""
    found = []
    box = shape.BoundBox
    deep = max(1e-4, min(0.01, 2e-3 * min(box.XLength, box.YLength, box.ZLength)))
    for face in shape.Faces:
        u0, u1, v0, v1 = face.ParameterRange
        flat = type(face.Surface).__name__ == "Plane"
        for part, high in ((0.5, 0.5),) if flat else ((0.05, 0.3), (0.22, 0.7), (0.4, 0.2), (0.6, 0.8), (0.75, 0.35), (0.92, 0.6)):
            u, v = u0 + (u1 - u0) * part, v0 + (v1 - v0) * high
            try:
                found.append(face.valueAt(u, v) - face.normalAt(u, v) * deep)
            except Exception:
                pass
    if len(found) > count:
        found = [found[i * len(found) // count] for i in range(count)]
    return [point for point in found if shape.isInside(point, 1e-7, False)]


def _apart_all(shapes):
    """True when no box of these shapes reaches into another's."""
    import numpy

    boxes = [shape.BoundBox for shape in shapes]
    low = numpy.array([(b.XMin, b.YMin, b.ZMin) for b in boxes]) + AT
    high = numpy.array([(b.XMax, b.YMax, b.ZMax) for b in boxes]) - AT
    return not any(numpy.all((low[:i] < high[i]) & (high[:i] > low[i]), axis=1).any() for i in range(1, len(shapes)))


def _holds(made, sign, base, others):
    """Is every piece in the join, and nothing of what was cut away in the rest? Asked at points of each piece."""
    pieces = [base] + others if sign == "+" else others
    if sign == "+" and len(pieces) > TOGETHER and _apart_all(pieces):  # (none reaches into another: their volumes add up)
        whole = sum(piece.Volume for piece in pieces)
        return abs(made.Volume - whole) < 1e-4 * whole
    left = max(1, (PROBES if sign == "+" else PROBES // 4) // max(1, len(made.Faces)))
    each = max(1, min(24, left // len(pieces)))
    if left < len(pieces):
        pieces = [pieces[i * len(pieces) // left] for i in range(left)]
    solids = [(solid, solid.BoundBox) for solid in made.Solids]
    for piece in pieces:
        for point in _probes(piece, each):
            within = any(box.isInside(point) and solid.isInside(point, 1e-6, sign == "+") for solid, box in solids)
            if within != (sign == "+"):
                return False
    return True


def _right(made, sign, base, others, kind):
    """The joined or cut shape (None: the kernel gave up on it) when it holds what it must; else made again, one after the
    other. The kernel sometimes leaves shapes out of a join without a word: of a rounded box from 23 pieces it dropped 12
    (2026-12-23)."""
    def good(shape):
        return kind != "solid" or _empty(shape, kind) or _holds(shape, sign, base, others)

    if made is not None and good(made):
        return made
    if len(others) <= ONE_BY_ONE:
        for clean in (True, False):
            try:
                again = _one_by_one(sign, base, others, clean)
                if good(again):
                    return again
            except Exception:
                pass
    if made is None:
        raise CodeError(
            tr("Joining did not work on these shapes. Move one of them a little (0.01) or change a size.") if sign == "+"
            else tr("Cutting did not work on these shapes. Move one of them a little (0.01) or change a size."))
    raise CodeError(
        tr("Joining these gives a wrong shape here. Move one of the shapes a little (0.01), or change a size a little.")
        if sign == "+" else
        tr("Cutting this gives a wrong shape here. Move one of the shapes a little (0.01), or change a size a little."))


def _together(sign, base, others):
    if sign == "+":
        made = _union([base] + list(others))
        return made[0].fuse(made[1:]) if len(made) > 1 else made[0]
    if sign == "-":
        return base.cut(_union(others))
    made = base
    for other in others:
        made = made.common(other)
    return made


def _one_by_one(sign, base, others, clean=True):
    made = base
    for other in others:
        made = made.fuse(other) if sign == "+" else made.cut(other)
        made = refined(made) if clean else made
    return made


def _boolean(sign, base, others, kind):
    if not others:
        return base
    try:
        made = _together(sign, base, others)
    except Exception:
        if sign == "&":
            raise CodeError(tr("The common part did not work on these shapes. Move one of them a little (0.01) or change a size."))
        made = None
    if sign != "&":
        made = _right(made, sign, base, list(others), kind)
    if _empty(made, kind):
        if sign == "&":
            raise CodeError(tr("These shapes have nothing in common, so nothing is left."))
        if sign == "-":
            raise CodeError(tr("Nothing is left: the cut takes the whole shape away."))
        raise CodeError(tr("Joining these shapes gave nothing."))
    if kind == "solid" and any(solid.Volume < 0 for solid in made.Solids):
        raise CodeError(tr("This gives a shape turned inside out. Move one of them a little (0.01)."))
    return made


class Shapes(Parts):
    """The words that make and change shapes, for one run of a program."""

    def __init__(self, inside=False):
        """inside: it runs in the window's own process (a headset has no other), where nothing can end one long
        calculation of the kernel: those are refused before they begin (_heavy)."""
        import FreeCAD as App
        import Part

        self.App, self.Part, self.V = App, Part, App.Vector
        self.count, self.inside = 0, inside
        Thing.room = self._heavy if inside else None
        self.unit, self.unit_name = 1.0, "mm"  # the program's (code_lang sets it)
        self.look = lambda: None  # looks at the clock and at Stop (code_lang sets it)

    def _heavy(self, count):
        if self.inside and count > AT_ONCE:
            raise CodeError(trn(
                "This is too much for one calculation on this device ({n} face or side, at most {most}): the window would stand still. Use fewer, or make it on a computer.",
                "This is too much for one calculation on this device ({n} faces or sides, at most {most}): the window would stand still. Use fewer, or make it on a computer.",
                count, most=AT_ONCE,
            ))

    def told(self, value):
        """A length in mm as the program counts it."""
        return "%.4g %s" % (value / self.unit, self.unit_name)

    def _in_unit(self, text):
        """What another tool of Fission 180 says in mm, in the program's unit."""
        import re

        if isinstance(text, Text):
            return Text(self._in_unit(text.english), lambda: self._in_unit(text.shown))
        return text if self.unit == 1.0 else re.sub(
            r"(?<![\w.])(\d+(?:\.\d+)?) mm\b", lambda found: self.told(float(found.group(1))), text)

    def told_point(self, point):
        return "(%.4g, %.4g)" % tuple(round(one / self.unit, 6) + 0.0 for one in (point.x, point.y))

    # -- what the interpreter asks -------------------------------------------------------------------
    @staticmethod
    def is_shape(value):
        return isinstance(value, Thing)

    def told_as(self, thing):
        low, high = self._box(thing)
        size = ["%.4g" % ((b - a) / self.unit) for a, b in zip(low, high)]
        return tfmt("{kind}, {size}", kind=thing.words, size="%s %s" % (" x ".join(size), self.unit_name))

    def call(self, name, given):
        self.count += 1
        return self._safely(name, getattr(self, "w_" + name), **given)

    def method(self, thing, name, given):
        self.count += 1
        return self._safely("." + name, getattr(self, "m_" + name), thing, **given)

    def _safely(self, name, function, *args, **named):
        try:
            found = function(*args, **named)
        except CodeError:
            raise
        except RecursionError:
            raise
        except Exception as exc:
            said = " ".join(str(exc).split())[:120]
            raise CodeError(tr("{name} did not work with these values ({error}).", name=name, error=said) if said
                            else tr("{name} did not work with these values.", name=name))
        if isinstance(found, Thing) and found._shape.isNull():
            raise CodeError(tr("{name} gave nothing with these values.", name=name))
        return found

    def binary(self, sign, a, others):
        self.count += 1
        for b in others:
            if a.kind == "path" or b.kind == "path":
                raise CodeError(tr("A path cannot be joined or cut. Send a flat shape along it with .sweep(path), or "
                                "make a strip of it with .thicken(3)."))
            if a.kind != b.kind:
                raise CodeError(
                    tr("A solid and a flat shape cannot be joined or cut. Make the flat one solid first: .extrude(5).")
                    if a.kind == "solid" else
                    tr("A flat shape and a solid cannot be joined or cut. Make the flat one solid first: .extrude(5)."))
            if a.kind == "flat":
                self._same_plane(a, b)
        if sign == "&":
            return Thing(a.kind, self._safely("&", _boolean, "&", a.shape(), [b.shape() for b in others], a.kind),
                         a.frame, clean=False)
        more = [piece for b in others for piece in b.pieces()]
        self.count += len(others)
        if a._sign == sign:
            return Thing(a.kind, a._shape, a.frame, sign, list(a._more) + more)
        return Thing(a.kind, a.shape(), a.frame, sign, more)

    def finish(self, things):
        """The part: a sound solid, or a compound of them (only a cut or a join can use several: code_step.py)."""
        thing = things[0]
        for other in things[1:]:
            thing = self.binary("+", thing, [other])
        shape = thing.whole()
        solids = [s for s in shape.Solids if s.Volume > 1e-9]
        if not solids:
            raise CodeError(tr("The part has no volume."))
        if not all(one.isValid() for one in solids):
            raise CodeError(tr("The part came out damaged. Change a size a little, or leave out the last fillet."))
        return solids[0] if len(solids) == 1 else self.Part.makeCompound(solids)

    def _same_plane(self, a, b):
        up = a.frame.Rotation.multVec(self.V(0, 0, 1))
        other = b.frame.Rotation.multVec(self.V(0, 0, 1))
        if up.cross(other).Length > 1e-7 or abs((b.frame.Base - a.frame.Base).dot(up)) > AT:
            raise CodeError(tr("These flat shapes do not lie on the same level, so they cannot be joined or cut. "
                            "Extrude them first, or move them to one height."))

    # -- helpers -------------------------------------------------------------------------------------
    def _solid(self, shape, clean=True):
        return Thing("solid", shape, None, clean=clean)

    def _flat(self, face, frame=None, clean=True):
        try:
            up = (frame or self.App.Placement()).Rotation.multVec(self.V(0, 0, 1))
            if face.ShapeType == "Face" and face.normalAt(0, 0).dot(up) < 0:
                face.reverse()
        except Exception:
            pass
        return Thing("flat", face, frame or self.App.Placement(), clean=clean)

    def _face(self, edges, what):
        wire = self.Part.Wire(self.Part.__sortEdges__(edges))
        if not wire.isClosed():
            raise CodeError(tr("{word}: the outline does not close.", word=what))
        return self.Part.Face(wire)

    def _exact(self, shape):
        """Its box, exact: a curved face's own corner points do not count (a B-spline's lie outside it)."""
        low, high = [1e99] * 3, [-1e99] * 3
        for one in list(shape.Faces) + list(shape.Edges):
            box = one.optimalBoundingBox(False, False) if one.ShapeType == "Edge" else None
            if box is None:
                continue
            for i, axis in enumerate("XYZ"):
                low[i] = min(low[i], getattr(box, axis + "Min"))
                high[i] = max(high[i], getattr(box, axis + "Max"))
        for face in shape.Faces:  # (a ball and a ring reach farther than their edges)
            if type(face.Surface).__name__ in ("Plane", "Cylinder", "Cone"):
                continue
            box = face.optimalBoundingBox(False, False)
            for i, axis in enumerate("XYZ"):
                low[i] = min(low[i], getattr(box, axis + "Min"))
                high[i] = max(high[i], getattr(box, axis + "Max"))
        return tuple(low), tuple(high)

    def _box(self, thing):
        return self._exact(thing.shape())

    # -- the design ----------------------------------------------------------------------------------
    def from_design(self, found, flat):
        """A body or sketch of the design (code_design.View.give): a sketch comes in its own coordinates and stands
        where it was drawn, or with `flat` lies on the ground."""
        self.count += 1
        kind, shape, frame = found
        if kind == "solid":
            return self._solid(shape)
        ground = self.App.Placement()
        thing = self._flat(shape, ground) if kind == "flat" else Thing("path", shape, ground)
        return thing if flat or frame is None else self._placed(thing, frame)

    # -- solids --------------------------------------------------------------------------------------
    def w_box(self, width, depth, height):
        return self._solid(self.Part.makeBox(width, depth, height, self.V(-width / 2.0, -depth / 2.0, 0)))

    def w_cylinder(self, diameter, height):
        return self._solid(self.Part.makeCylinder(diameter / 2.0, height))

    def w_cone(self, bottom, top, height):
        if bottom < 0 or top < 0 or bottom + top < 1e-4:
            raise CodeError(tr("cone: a diameter is below 0, or both are 0."))
        if abs(bottom - top) < 1e-7:
            return self.w_cylinder(bottom, height)
        return self._solid(self.Part.makeCone(bottom / 2.0, top / 2.0, height))

    def w_sphere(self, diameter):
        return self._solid(self.Part.makeSphere(diameter / 2.0))

    def w_torus(self, diameter, thickness):
        if thickness >= diameter:
            raise CodeError(tr("torus: the thickness must be smaller than the diameter, or the ring has no hole."))
        return self._solid(self.Part.makeTorus(diameter / 2.0, thickness / 2.0))

    # -- flat shapes ---------------------------------------------------------------------------------
    def w_rectangle(self, width, depth, round):  # noqa: A002
        x, y = width / 2.0, depth / 2.0
        if round < 0 or round > min(x, y) + 1e-9:
            raise CodeError(tr("rectangle: round must be between 0 and half the short side ({length}).", length=self.told(min(x, y))))
        if round > 1e-7 and abs(round - min(x, y)) <= 1e-9:
            if abs(x - y) < 1e-9:
                return self.w_circle(width)
            if x > y:
                return self.w_slot(width, depth)
            return self.m_turn(self.w_slot(depth, width), 90.0, (0, 0, 1), (0, 0, 0))
        corners = [(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)]
        return self._flat(self._face(self._edges(corners, True, round, "rectangle"), "rectangle"))

    def w_circle(self, diameter):
        return self._flat(self.Part.Face(self.Part.Wire(self.Part.makeCircle(diameter / 2.0))))

    def w_ellipse(self, width, depth):
        if abs(width - depth) < 1e-7:
            return self.w_circle(width)
        long, short = max(width, depth) / 2.0, min(width, depth) / 2.0
        curve = self.Part.Ellipse(self.V(), long, short)
        if depth > width:
            curve.rotate(self.App.Placement(self.V(), self.App.Rotation(self.V(0, 0, 1), 90)))
        return self._flat(self.Part.Face(self.Part.Wire(curve.toShape())))

    def w_slot(self, length, width):
        if length < width - 1e-9:
            raise CodeError(tr("slot: the length (over all) must be at least the width."))
        if length < width + 1e-7:
            return self.w_circle(width)
        a, r = (length - width) / 2.0, width / 2.0
        V, Part = self.V, self.Part
        return self._flat(self._face([
            Part.makeLine(V(-a, -r), V(a, -r)), Part.Arc(V(a, -r), V(a + r, 0), V(a, r)).toShape(),
            Part.makeLine(V(a, r), V(-a, r)), Part.Arc(V(-a, r), V(-a - r, 0), V(-a, -r)).toShape()], "slot"))

    def w_regular_polygon(self, sides, diameter, flats):
        if not 3 <= sides <= 1000:
            raise CodeError(tr("regular_polygon: from 3 to 1000 sides."))
        r = diameter / 2.0
        if flats:
            r /= math.cos(math.pi / sides)
        corners = [(r * math.cos(2 * math.pi * i / sides), r * math.sin(2 * math.pi * i / sides), 0)
                   for i in range(sides)]
        return self._flat(self._face(self._edges(corners, True, 0.0, "regular_polygon"), "regular_polygon"))

    def w_polygon(self, points, round, smooth):  # noqa: A002
        for one in points:
            ends = [one.through, one.to] if isinstance(one, Arc) else [one]
            if any(abs(p[2]) > TOL for p in ends):
                raise CodeError(tr("polygon: its points are (x, y); it lies on z = 0. Move it afterwards."))
        edges = self._smooth(points, True, "polygon") if smooth else self._edges(points, True, round, "polygon")
        self._crossing(edges, "polygon")
        face = self._face(edges, "polygon")
        if face.Area < 1e-8 or not face.isValid():
            raise CodeError(tr("polygon: these points enclose no area, or the outline crosses itself."))
        return self._flat(face)

    def w_text(self, words, size, font, bold):
        import os

        from . import fonts, text, text_core

        if not words.strip():
            raise CodeError(tr("text: there are no letters."))
        if len(words) > 500:
            raise CodeError(tr("text: at most 500 letters."))
        self._heavy(10 * len(words))
        file = FONTS.get((font.strip().lower(), bold))
        if file is None:
            raise CodeError(tr('text: the fonts are "plain" and "tech".'))
        info = fonts.read_info(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", file))
        height = size * info.units_per_em / float(info.cap_height or 0.7 * info.units_per_em)
        thick = bold and font.strip().lower() == "plain"  # (the bundled plain font has no bold of its own)
        glyphs, lines = text_core.block(words, info, height, bold=thick)
        shapes = text.font_glyphs(info, False)
        faces, base = [], lines[0][2]
        scale = text_core.em_scale(info, height) * info.units_per_em / text.CACHE_EM
        drawn = {}  # letter -> its faces, in their size, at (0, 0)
        for glyph in glyphs:
            if not glyph.char.isspace() and not info.has_char(glyph.char):
                raise CodeError(tr("text: the font has no letter {letter}.", letter=glyph.char))
            if glyph.char not in drawn:
                self.look()
                drawn[glyph.char] = letter = []
                for face in shapes.get(glyph.char).faces:
                    copy = face.copy()
                    copy.scale(scale)
                    letter += self._thicker(copy, text.CACHE_EM / 48.0 * scale, size) if thick else [copy]
            for face in drawn[glyph.char]:
                copy = face.copy()
                copy.translate(self.V(glyph.x, glyph.y - base, 0))
                faces.append(copy)
        if not faces:
            raise CodeError(tr("text: there are no letters."))
        return Thing("flat", faces[0] if len(faces) == 1 else self.Part.makeCompound(faces), self.App.Placement())

    def _thicker(self, letter, by, size):
        """The letter grown all round, its outline drawn anew: the kernel's own has edges a ten-thousandth of a mm long
        and curves its joins and cuts go wrong with ("Anna" on a tag came out damaged)."""
        Part = self.Part

        def drawn(wire):
            edges = [e for e in wire.OrderedEdges if e.Length > 0.004 * size]
            rows = []
            for edge in edges:
                points = edge.discretize(2 if type(edge.Curve).__name__ == "Line" else 9)
                if edge.Orientation == "Reversed" and rows and (points[0] - rows[-1][1][-1]).Length > (
                        points[-1] - rows[-1][1][-1]).Length:
                    points.reverse()
                rows.append((type(edge.Curve).__name__, points))
            first, following = rows[0][1], rows[1 % len(rows)][1]
            if min((first[0] - p).Length for p in (following[0], following[-1])) < min(
                    (first[-1] - p).Length for p in (following[0], following[-1])):
                first.reverse()
            for before, now in zip(rows, rows[1:]):
                if (now[1][0] - before[1][-1]).Length > (now[1][-1] - before[1][-1]).Length:
                    now[1].reverse()
            made = []
            for i, (kind, points) in enumerate(rows):
                points[0] = rows[i - 1][1][-1]
                if kind == "Line":
                    made.append(Part.makeLine(points[0], points[-1]))
                elif kind == "Circle":
                    made.append(Part.Arc(points[0], points[4], points[-1]).toShape())
                else:
                    curve = Part.BSplineCurve()
                    curve.interpolate(points)
                    made.append(curve.toShape())
            return Part.Face(Part.Wire(made))

        found = []
        for face in letter.makeOffset2D(by, 0, False, False, False).Faces:
            outer = drawn(face.OuterWire)
            holes = [drawn(w) for w in face.Wires if not w.isSame(face.OuterWire)]
            new = outer.cut(holes).Faces if holes else [outer]
            if len(new) != 1 or not new[0].isValid() or abs(new[0].Area - face.Area) > 2e-3 * face.Area:
                new = [face]
            found += new
        return found

    # -- paths ---------------------------------------------------------------------------------------
    def w_line(self, points, round, smooth):  # noqa: A002
        first, last = points[0], points[-1].to if isinstance(points[-1], Arc) else points[-1]
        ring = len(points) > 3 and not isinstance(first, Arc) and (self.V(*first) - self.V(*last)).Length < TOL
        if smooth:
            edges = self._smooth(points, ring, "line")
        else:
            edges = self._edges(points, ring, round, "line")
        return Thing("path", self.Part.Wire(edges), self.App.Placement())

    def w_helix(self, diameter, pitch, height, top, left):
        if height / pitch > 500:
            raise CodeError(tr("helix: more than 500 turns."))
        slope = 0.0
        if top is not None:
            if top <= 0:
                raise CodeError(tr("helix: top must be larger than 0."))
            slope = math.degrees(math.atan((top - diameter) / 2.0 / height))
        wire = self.Part.makeLongHelix(pitch, height, diameter / 2.0, slope, left)
        return Thing("path", self.Part.Wire(wire.Edges), self.App.Placement(), pitch=pitch)

    def _smooth(self, points, closed, what):
        if any(isinstance(one, Arc) for one in points):
            raise CodeError(tr("{word}: smooth and arc(...) do not go together.", word=what))
        found = _apart([self.V(*one) for one in points], closed)
        if len(found) < (3 if closed else 2):
            raise CodeError(tr("{word}: too few different points.", word=what))
        if len(found) == 2:
            return [self.Part.makeLine(*found)]
        curve = self.Part.BSplineCurve()
        curve.interpolate(Points=found, PeriodicFlag=closed)
        return [curve.toShape()]

    def _edges(self, points, closed, radius, what):
        """The lines and arcs through the points, their corners rounded."""
        V, Part = self.V, self.Part
        if radius < 0:
            raise CodeError(tr("{word}: round must not be below 0.", word=what))
        if isinstance(points[0], Arc):
            raise CodeError(tr("{word}: the first point is (x, y); arc(...) goes on from a point.", word=what))
        nodes, bends = [V(*points[0])], [None]  # bends[i]: the point an arc to nodes[i] goes through
        for one in points[1:]:
            to = V(*(one.to if isinstance(one, Arc) else one))
            if (to - nodes[-1]).Length < TOL and not isinstance(one, Arc):
                continue
            nodes.append(to)
            bends.append(V(*one.through) if isinstance(one, Arc) else None)
        if closed:
            if (nodes[-1] - nodes[0]).Length < TOL and len(nodes) > 1:
                bends[0] = bends[-1]
                nodes.pop()
                bends.pop()
        if len(nodes) < 2 or closed and len(nodes) < 3 and not any(bends):
            raise CodeError(tr("{word}: too few different points.", word=what))
        count = len(nodes)
        last = count if closed else count - 1  # the number of sides; side i runs from node i to node i + 1
        ends = {}  # node -> (where its round starts, its middle, where it ends)
        used = {}
        for i in range(count):
            if radius <= 0 or not closed and i in (0, count - 1):
                continue
            before, after = nodes[i - 1], nodes[(i + 1) % count]
            if bends[i] is not None or bends[(i + 1) % count] is not None:
                continue  # (a corner beside an arc stays as it is)
            u, w = (before - nodes[i]).normalize(), (after - nodes[i]).normalize()
            angle = u.getAngle(w)
            if angle > math.pi - 1e-6:
                continue
            if angle < 1e-6:
                raise CodeError(tr("{word}: the line turns straight back at {point}.",
                                   word=what, point=self.told_point(nodes[i])))
            cut = radius / math.tan(angle / 2.0)
            for side, room in (((i - 1) % count, (before - nodes[i]).Length), (i, (after - nodes[i]).Length)):
                used[side] = used.get(side, 0.0) + cut
                if used[side] > room + 1e-9:
                    raise CodeError(tr("{word}: round={radius} is too large for the corner at {point}.",
                                       word=what, radius=self.told(radius), point=self.told_point(nodes[i])))
            middle = (u + w).normalize()
            centre = nodes[i] + middle * (radius / math.sin(angle / 2.0))
            ends[i] = (nodes[i] + u * cut, centre - middle * radius, nodes[i] + w * cut)
        edges = []
        for side in range(last):
            i, j = side, (side + 1) % count
            start, stop = ends[i][2] if i in ends else nodes[i], ends[j][0] if j in ends else nodes[j]
            if bends[j] is not None:
                edges.append(self._arc_edge(start, bends[j], stop, what))
            elif (stop - start).Length > TOL:
                edges.append(Part.makeLine(start, stop))
            if j in ends:
                edges.append(Part.Arc(*ends[j]).toShape())
        return edges

    def _arc_edge(self, start, through, stop, what):
        if (stop - start).Length < TOL or (through - start).cross(stop - start).Length < 1e-9:
            raise CodeError(tr("{word}: an arc needs three points that are not in one line.", word=what))
        return self.Part.Arc(start, through, stop).toShape()

    def _crossing(self, edges, what):
        """Refuses an outline that crosses or touches itself (a bow tie: OpenCASCADE takes it for a face)."""
        import numpy

        count = len(edges)
        if count > SIDES:
            raise CodeError(trn(
                "{word}: {n} side is too many (at most {most}). Take fewer points, or smooth=True for a curve through them.",
                "{word}: {n} sides are too many (at most {most}). Take fewer points, or smooth=True for a curve through them.",
                count, word=what, most=SIDES,
            ))
        self._heavy(count)
        if count < 2:
            return
        curved = [type(edge.Curve).__name__ != "Line" for edge in edges]
        ends = [(edge.valueAt(edge.FirstParameter), edge.valueAt(edge.LastParameter)) for edge in edges]
        a = numpy.array([(p.x, p.y) for p, _q in ends])
        b = numpy.array([(q.x, q.y) for _p, q in ends])
        low, high = numpy.minimum(a, b) - TOL, numpy.maximum(a, b) + TOL
        for i, edge in enumerate(edges):
            if curved[i]:
                box = edge.optimalBoundingBox(False, False)
                low[i], high[i] = (box.XMin - TOL, box.YMin - TOL), (box.XMax + TOL, box.YMax + TOL)
        along = b - a
        round_ = numpy.array(curved)

        def beside(points, i, others):
            """On which side of line i (or of the lines `others`, for line i's own ends) the points lie, in mm."""
            way = along[others] if i is None else along[i]
            base = a[others] if i is None else a[i]
            size = numpy.sqrt((way ** 2).sum(axis=-1))
            return (way[..., 0] * (points[..., 1] - base[..., 1]) - way[..., 1] * (points[..., 0] - base[..., 0])) / size

        def cross(one, two):
            return one <= TOL and two >= -TOL or two <= TOL and one >= -TOL

        for i in range(count - 1):
            rest = numpy.arange(i + 1, count)
            rest = rest[numpy.all((low[rest] <= high[i]) & (high[rest] >= low[i]), axis=1)]
            lines = rest[~round_[rest]] if not curved[i] else rest[:0]
            if len(lines):
                c, d = beside(a[lines], i, None), beside(b[lines], i, None)
                e, f = beside(a[i], None, lines), beside(b[i], None, lines)
                for j, c1, d1, e1, f1 in zip(lines.tolist(), c, d, e, f):
                    if j - i in (1, count - 1) and count > 2:
                        # neighbours share an end; they lie on each other when the outline turns straight back
                        if abs(c1) < TOL and abs(d1) < TOL and (along[i] * along[j]).sum() < 0:
                            raise CodeError(tr("{word}: the outline turns straight back at {point}.", word=what,
                                               point=self.told_point(self.V(*(b[i] if j == i + 1 else a[i]), 0))))
                    elif cross(c1, d1) and cross(e1, f1):
                        part = c1 / (c1 - d1) if abs(c1 - d1) > 1e-12 else float(
                            not numpy.all((a[j] >= low[i]) & (a[j] <= high[i])))  # (in one line: the end that touches)
                        self._crosses(what, self.V(*(a[j] + along[j] * min(1.0, max(0.0, part))), 0))
            for j in (rest if curved[i] else rest[round_[rest]]).tolist():
                shared = [p for p in ends[i] for q in ends[j] if (p - q).Length < TOL] \
                    if j - i in (1, count - 1) else []
                try:
                    found = [self.V(p.X, p.Y, p.Z) for p in edges[i].Curve.intersectCC(edges[j].Curve)]
                except Exception:  # (the same circle: they lie on each other where their middles do)
                    found = [edges[k].valueAt((edges[k].FirstParameter + edges[k].LastParameter) / 2.0) for k in (i, j)]
                for p in found + ([] if shared else list(ends[i]) + list(ends[j])):
                    if all((p - q).Length > 10 * TOL for q in shared) and all(
                            edges[k].distToShape(self.Part.Vertex(p))[0] < TOL for k in (i, j)):
                        self._crosses(what, p)

    def _crosses(self, what, point):
        raise CodeError(tr("{word}: the outline crosses or touches itself at {point}.",
                           word=what, point=self.told_point(point)))

    # -- flat to solid -------------------------------------------------------------------------------
    def w_loft(self, shapes, straight):
        if len(shapes) < 2:
            raise CodeError(tr("loft: at least two flat shapes."))
        wires = []
        for one in shapes:
            if one.kind != "flat":
                raise CodeError(tr("loft: the shapes must be flat, and one is {kind}.", kind=one.words))
            faces = one.whole().Faces
            if len(faces) != 1 or len(faces[0].Wires) != 1:
                raise CodeError(tr("loft: each shape must be one outline without holes. Loft the hole on its own and cut "
                                "it: outside - inside."))
            wires.append(faces[0].OuterWire)
        self._heavy(2 * sum(len(wire.Edges) for wire in wires))
        for a, b in zip(shapes, shapes[1:]):
            up = a.frame.Rotation.multVec(self.V(0, 0, 1))
            if (b.frame.Base - a.frame.Base).Length < TOL and up.cross(
                    b.frame.Rotation.multVec(self.V(0, 0, 1))).Length < 1e-9:
                raise CodeError(tr("loft: two of the shapes lie on the same level. Move them up first: .move(z=20)."))
        return self._solid(_sound(self.Part.makeLoft(wires, True, straight), "loft"))

    def m_extrude(self, flat, height, taper, twist, both):
        if abs(height) < 1e-6:
            raise CodeError(tr(".extrude: the height must not be 0."))
        if abs(twist) > 1e-9 and abs(taper) > 1e-9:
            raise CodeError(tr(".extrude: taper and twist do not go together. Use loft with turned shapes."))
        up = flat.frame.Rotation.multVec(self.V(0, 0, 1))
        shape = flat.whole()
        if both:
            shape = shape.copy()
            shape.translate(up * (-height / 2.0))
        way = up * height
        if abs(twist) > 1e-9:
            if abs(twist) > 14400:  # (more: a minute, then the kernel gives up)
                raise CodeError(tr(".extrude: twist is more than 40 turns."))
            self._heavy(shape.countSubElements("Edge") * max(1.0, abs(twist) / 360.0))
            solids = [self._twisted(face, way, twist) for face in shape.Faces]
        elif abs(taper) > 1e-9:
            if abs(taper) > 80:
                raise CodeError(tr(".extrude: taper must be between -80 and 80 degrees."))
            solids = [self._tapered(face, way, taper) for face in shape.Faces]
        else:
            solids = [face.extrude(way) for face in shape.Faces]
        return self._solids(solids, ".extrude")

    def _solids(self, solids, what):
        if not solids:
            raise CodeError(tr("{word}: the flat shape is empty.", word=what))
        made = Thing("solid", solids[0], None, "+", solids[1:]) if len(solids) > 1 else self._solid(solids[0])
        _sound(made.shape(), what)
        return made

    def _tapered(self, face, way, taper):
        from . import extrude_prism

        try:
            return extrude_prism.tapered(face, way, taper, holes="fusion")
        except extrude_prism.PrismError as exc:
            raise CodeError(tr(".extrude: {error}", error=self._in_unit(str(exc))))

    def _twisted(self, face, way, twist):
        """Every outline pushed up along the axis while a helix turns it; the holes the same way, cut out."""
        Part, V = self.Part, self.V
        height, up = way.Length, way * (1.0 / way.Length)
        frame = self.App.Rotation(V(0, 0, 1), up)
        reach = max(max((v.Point - up * v.Point.dot(up)).Length for v in face.Vertexes), 1.0)
        spine = Part.Wire(Part.makeLine(V(), up * height))
        turn = abs(twist)
        helix = Part.makeHelix(height * 360.0 / turn, height, reach, 0, twist < 0)
        helix.Placement = self.App.Placement(V(), frame)
        level = up * face.Vertexes[0].Point.dot(up)
        spine.translate(level)
        helix.translate(level)

        def one(wire):
            maker = Part.BRepOffsetAPI.MakePipeShell(spine)
            maker.setAuxiliarySpine(Part.Wire(helix.Edges), True, 0)
            maker.setTolerance(1e-5, 1e-5, 1e-3)
            maker.add(wire, False, False)
            maker.build()
            maker.makeSolid()
            solid = maker.shape()
            return solid if solid.Volume > 0 else solid.reversed()

        solid = one(face.OuterWire)
        for wire in face.Wires:
            if not wire.isSame(face.OuterWire):
                solid = solid.cut(one(wire))
        return solid

    def _on_ground(self, flat, what):
        up = flat.frame.Rotation.multVec(self.V(0, 0, 1))
        if abs(up.z - 1.0) > 1e-9 or abs(flat.frame.Base.z) > AT:
            raise CodeError(tr("{word} takes a flat shape that still lies on z = 0 (moved in x and y only).", word=what))

    def m_revolve(self, flat, angle):
        self._on_ground(flat, ".revolve")
        if not 0 < abs(angle) <= 360:
            raise CodeError(tr(".revolve: the angle must be between 0 and 360."))
        shape = flat.whole()
        low, high = self._exact(shape)
        if low[0] < -AT:
            raise CodeError(tr(".revolve: the flat shape reaches over the axis (its lowest x is {low}; x is the distance from "
                            "the axis). Move it: .move(x=...).", low=self.told(low[0])))
        stood = shape.copy()
        stood.rotate(self.V(), self.V(1, 0, 0), 90)
        solids = []
        for face in stood.Faces:
            solid = face.revolve(self.V(), self.V(0, 0, 1), angle)
            solids.append(solid if solid.Volume > 0 else solid.reversed())
        return self._solids(solids, ".revolve")

    def m_sweep(self, flat, path):
        self._on_ground(flat, ".sweep")
        wire = path.shape()
        edges = wire.OrderedEdges
        first = edges[0]
        start = wire.OrderedVertexes[0].Point
        at = first.FirstParameter if (first.valueAt(first.FirstParameter) - start).Length < 1e-5 \
            else first.LastParameter
        ahead = first.tangentAt(at)
        if at == first.LastParameter:
            ahead = ahead * -1.0
        up = self.V(0, 0, 1)
        if path.pitch:  # x away from the coil's axis, y along it
            up = path.frame.Rotation.multVec(up)
            side = start - path.frame.Base
            side = side - up * side.dot(up)
            side = (side - ahead * side.dot(ahead)).normalize()
        elif ahead.cross(up).Length < 1e-6:
            side = self.V(1, 0, 0)
            up = self.V(0, 1, 0)
        else:
            side = ahead.cross(up).normalize()
        up = up - ahead * up.dot(ahead)
        up = (up - side * up.dot(side)).normalize()
        out = side.cross(up)
        m = self.App.Matrix(side.x, up.x, out.x, start.x, side.y, up.y, out.y, start.y,
                            side.z, up.z, out.z, start.z, 0, 0, 0, 1)
        shape = flat.whole().copy()
        self._heavy(shape.countSubElements("Edge") * max(len(edges), wire.Length / path.pitch / 9 if path.pitch else 0))
        shape.transformShape(m, True)
        closed = wire.isClosed()
        winds = any(type(e.Curve).__name__ not in ("Line", "Circle") for e in edges) and not _planar(wire)

        def one(outline):
            made = wire.makePipeShell([outline], not closed, winds, 1)
            solid = made if made.Solids else self.Part.Solid(made.Shells[0])
            solid = solid.Solids[0]
            return solid if solid.Volume > 0 else solid.reversed()

        solids = []
        for face in shape.Faces:
            solid = one(face.OuterWire)
            for inner in face.Wires:
                if not inner.isSame(face.OuterWire):
                    solid = solid.cut(one(inner))
            solids.append(solid)
        made = self._solids(solids, ".sweep")
        if not made.shape().isValid():
            raise CodeError(TOO_THICK)
        self._through_itself(made.shape(), shape, wire, start, up, path.pitch)
        return made

    def _through_itself(self, solid, section, wire, start, up, pitch):
        """Refuses a sweep that runs through itself. The kernel calls it valid, its volume counts what is there twice, and
        later cuts go wrong. Where the path comes near itself or bends sharply the kernel's own check decides."""
        points = [p for edge in section.Edges for p in edge.discretize(12)]
        if pitch:
            along = [(p - start).dot(up) for p in points]
            if max(along) - min(along) < pitch * 0.99:
                return
        elif not _near_itself(wire, max((p - start).Length for p in points)):
            return
        self.look()
        try:
            solid.copy().check(True)
        except Exception as exc:
            if "SelfIntersect" not in str(exc):
                return
            raise CodeError(tr(
                ".sweep: the turns of the coil touch each other: each lies {pitch} above the last, and the shape is "
                "{height} high. Make the pitch (the second number of helix) larger than that, or the shape smaller.",
                pitch=self.told(pitch), height=self.told(max(along) - min(along))) if pitch else THROUGH)

    def m_offset(self, flat, distance, round):  # noqa: A002
        if abs(distance) < 1e-7:
            return flat
        faces = []
        for face in flat.whole().Faces:
            try:
                made = face.makeOffset2D(distance, 0 if round else 2, False, False, False)
                if not made.Faces or made.Area < 1e-9 or not made.isValid():
                    raise ValueError()
            except Exception:
                try:
                    made = face.makeOffset2D(distance, 0, False, False, False)
                except Exception:
                    made = None
            if made is None or not made.Faces or made.Area < 1e-9:
                raise CodeError(tr(".offset: {distance} is too much for this shape: nothing is left.", distance=self.told(distance)))
            faces += made.Faces
        if distance > 0:
            return Thing("flat", faces[0], flat.frame, "+", faces[1:]) if len(faces) > 1 \
                else self._flat(faces[0], flat.frame)
        return self._flat(faces[0] if len(faces) == 1 else self.Part.makeCompound(faces), flat.frame)

    def m_thicken(self, path, width):
        Part, V = self.Part, self.V
        up = path.frame.Rotation.multVec(V(0, 0, 1))
        wire = path.shape()
        level = path.frame.Base.dot(up)
        if any(abs(p.dot(up) - level) > AT for e in wire.Edges for p in e.discretize(9)):
            raise CodeError(tr(".thicken: the path does not lie flat. Use circle(3).sweep(path)."))
        r, faces = width / 2.0, []
        for edge in wire.Edges:
            curve = type(edge.Curve).__name__
            if curve == "Line":
                a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
                side = up.cross(b - a).normalize() * r
                faces.append(Part.Face(Part.makePolygon([a - side, b - side, b + side, a + side, a - side])))
            elif curve == "Circle" and edge.Curve.Radius > r + 1e-6:
                rims = [edge.Curve.copy() for _ in range(2)]
                rims[0].Radius, rims[1].Radius = edge.Curve.Radius - r, edge.Curve.Radius + r
                inner, outer = (rim.toShape(edge.FirstParameter, edge.LastParameter) for rim in rims)
                if edge.isClosed():
                    faces.append(Part.Face(Part.Wire(outer)).cut(Part.Face(Part.Wire(inner))).Faces[0])
                else:
                    faces.append(self._face([
                        inner, outer, Part.makeLine(inner.valueAt(inner.FirstParameter),
                                                    outer.valueAt(outer.FirstParameter)),
                        Part.makeLine(inner.valueAt(inner.LastParameter), outer.valueAt(outer.LastParameter))],
                        ".thicken"))
            else:
                try:
                    made = Part.Wire(edge).makeOffset2D(r, 0, False, False, False)
                    faces += made.Faces or [Part.Face(w) for w in made.Wires]
                except Exception:
                    raise CodeError(tr(".thicken: the strip is too wide for a bend of the path."))
        for vertex in wire.Vertexes:
            faces.append(Part.Face(Part.Wire(Part.makeCircle(r, vertex.Point, up))))
        return Thing("flat", faces[0], path.frame, "+", faces[1:])

    # -- place and repeat ----------------------------------------------------------------------------
    def _placed(self, thing, place):
        """The shape moved and turned as it is (no new geometry)."""
        def moved(shape):
            copy = shape.copy()
            copy.Placement = place.multiply(copy.Placement)
            return copy

        frame = place.multiply(thing.frame) if thing.frame is not None else None
        return Thing(thing.kind, moved(thing._shape), frame, thing._sign, [moved(s) for s in thing._more],
                     thing.clean, thing.pitch)

    def m_move(self, thing, x, y, z):
        return self._placed(thing, self.App.Placement(self.V(x, y, z), self.App.Rotation()))

    def _turn_place(self, angle, axis, about):
        return self.App.Placement(self.V(), self.App.Rotation(self.V(*axis), angle), self.V(*about))

    def m_turn(self, thing, angle, axis, about):
        return self._placed(thing, self._turn_place(angle, axis, about))

    def m_mirror(self, thing, axis, at):
        normal = self.V(*axis)
        shape = thing.shape().mirror(normal * at, normal)
        frame = thing.frame
        if frame is not None:
            def flip(v):
                return v - normal * (2.0 * v.dot(normal))

            x, z = (flip(frame.Rotation.multVec(self.V(*one))) for one in ((1, 0, 0), (0, 0, 1)))
            y = z.cross(x)
            base = flip(frame.Base - normal * at) + normal * at
            frame = self.App.Placement(base, self.App.Rotation(x, y, z, "ZXY"))
        if thing.kind == "flat":
            return self._flat(shape, frame, clean=thing.clean)
        return Thing(thing.kind, shape, frame, clean=thing.clean, pitch=thing.pitch)

    def m_scale(self, thing, x, y, z):
        y, z = x if y is None else y, x if z is None else z
        if min(abs(x), abs(y), abs(z)) < 1e-6 or min(x, y, z) < 0 or max(x, y, z) > 1e6:
            raise CodeError(tr(".scale: the numbers must be above 0. To flip a shape use .mirror."))
        shape = thing.shape()
        frame = thing.frame
        if abs(x - y) < 1e-12 and abs(x - z) < 1e-12:
            shape = shape.copy()
            shape = shape.scaled(x) if hasattr(shape, "scaled") else shape.scale(x)
        else:
            m = self.App.Matrix()
            m.scale(self.V(x, y, z))
            shape = shape.transformGeometry(m)
            if frame is not None and (abs(abs(frame.Rotation.multVec(self.V(0, 0, 1)).z) - 1.0) > 1e-9):
                raise CodeError(tr(".scale: a flat shape is scaled before it is turned."))
        if frame is not None:
            b = frame.Base
            frame = self.App.Placement(self.V(b.x * x, b.y * y, b.z * z), frame.Rotation)
        return Thing(thing.kind, shape, frame, clean=thing.clean, pitch=thing.pitch * (x if x == y == z else z))

    def _copies(self, thing, places):
        self.count += len(places)
        shape = thing.shape()
        made = []
        for place in places:
            copy = shape.copy()
            copy.Placement = place.multiply(copy.Placement)
            made.append(copy)
        return Thing(thing.kind, made[0], thing.frame, "+" if len(made) > 1 else "", made[1:], thing.clean)

    def m_repeat(self, thing, count, x, y, z):
        if count > 1 and max(abs(x), abs(y), abs(z)) < 1e-7:
            raise CodeError(tr(".repeat: say how far from one to the next: .repeat(5, x=10)."))
        return self._copies(thing, [
            self.App.Placement(self.V(x * i, y * i, z * i), self.App.Rotation()) for i in range(count)])

    def m_repeat_round(self, thing, count, angle, axis, about):
        if thing.kind == "flat" and abs(abs(self.V(*axis).dot(
                thing.frame.Rotation.multVec(self.V(0, 0, 1)))) - 1.0) > 1e-9:
            raise CodeError(tr(".repeat_round: a flat shape can only be repeated round the axis it faces. Extrude it "
                            "first."))
        if not 0 < abs(angle) <= 360:
            raise CodeError(tr(".repeat_round: the angle must be between 0 and 360."))
        step = angle / count if abs(abs(angle) - 360.0) < 1e-9 else angle / max(1, count - 1)
        return self._copies(thing, [self._turn_place(step * i, axis, about) for i in range(count)])

    def w_union(self, shapes):
        return shapes[0] if len(shapes) == 1 else self.binary("+", shapes[0], shapes[1:])

    def w_intersection(self, shapes):
        return shapes[0] if len(shapes) == 1 else self.binary("&", shapes[0], shapes[1:])

    # -- edges ---------------------------------------------------------------------------------------
    def m_fillet(self, thing, radius, edges, near):
        return self._blend(thing, "fillet", radius, edges, near)

    def m_chamfer(self, thing, size, edges, near):
        return self._blend(thing, "chamfer", size, edges, near)

    def _blend(self, thing, what, size, text, near):
        shape = thing.whole()
        self._heavy(shape.countSubElements("Face"))
        picked = Picker(self, shape).edges(text, near, "." + what)
        self._heavy(4 * len(picked))

        def made(value):
            try:
                found = getattr(shape, "makeFillet" if what == "fillet" else "makeChamfer")(value, picked)
                if len(found.Solids) == len(shape.Solids) and found.Volume > 0 and found.isValid():
                    from . import fillet_robust

                    if fillet_robust.sound(found, shape):
                        return found
            except Exception:
                pass
            return None

        found = made(size)
        if found is not None:
            return self._solid(found if found.ShapeType != "Compound" or len(found.Solids) > 1 else found.Solids[0])
        works, low, high = None, 0.0, size
        for _ in range(7):
            self.look()
            half = (low + high) / 2.0
            if made(half) is not None:
                low = works = half
            else:
                high = half
        many = len(picked)
        if works is None:
            raise CodeError(trn(
                ".{word}: these {n} edges cannot take one at this place. Choose other edges, or make it before the cuts "
                "beside them.",
                ".{word}: these {n} edges cannot take one at this place. Choose other edges, or make it before the cuts "
                "beside them.", many, word=what))
        size, works = self.told(size), "%.3g %s" % (works / self.unit, self.unit_name)
        raise CodeError(
            trn(".fillet: radius {size} is too large for the {n} edges chosen; about {works} works.",
                ".fillet: radius {size} is too large for the {n} edges chosen; about {works} works.",
                many, size=size, works=works) if what == "fillet" else
            trn(".chamfer: size {size} is too large for the {n} edges chosen; about {works} works.",
                ".chamfer: size {size} is too large for the {n} edges chosen; about {works} works.",
                many, size=size, works=works))

    def m_shell(self, thing, wall, open, near):  # noqa: A002
        from . import shelling

        shape = thing.whole()
        if len(shape.Solids) != 1:
            raise CodeError(trn(".shell: the shape is in {n} pieces.", ".shell: the shape is in {n} pieces.",
                                len(shape.Solids)))
        solid = shape.Solids[0]
        self._heavy(shape.countSubElements("Face"))
        names = []
        if open.strip():
            faces = Picker(self, solid).faces(open, near, ".shell")
            names = ["Face%d" % (i + 1) for i, face in enumerate(solid.Faces) if any(face.isSame(f) for f in faces)]
        try:
            made = shelling.build(solid, names, {"inside": wall, "direction": "inside"})
        except shelling.ShellError as exc:
            raise CodeError(tr(".shell: {error}", error=self._in_unit(str(exc))))
        return self._solid(made, clean=False)

    # -- measure -------------------------------------------------------------------------------------
    def m_low(self, thing):
        return self._box(thing)[0]

    def m_high(self, thing):
        return self._box(thing)[1]

    def m_size(self, thing):
        low, high = self._box(thing)
        return tuple(b - a for a, b in zip(low, high))

    def m_center(self, thing):
        low, high = self._box(thing)
        return tuple((a + b) / 2.0 for a, b in zip(low, high))

    def m_volume(self, thing):
        from . import mass_exact

        return float(mass_exact.volume(thing.shape()))

    def m_area(self, thing):
        from . import mass_exact

        return float(mass_exact.area(thing.shape()))

    def m_length(self, thing):
        return float(sum(edge.Length for edge in thing.shape().Edges))


def _sound(shape, what):
    if shape.isNull() or not shape.Solids or shape.Volume < 1e-9:
        raise CodeError(tr("{word}: nothing solid comes out of this.", word=what))
    return shape


def _apart(points, closed):
    found = []
    for point in points:
        if not found or (point - found[-1]).Length > TOL:
            found.append(point)
    if closed and len(found) > 1 and (found[0] - found[-1]).Length < TOL:
        found.pop()
    return found


def _planar(wire):
    try:
        return wire.findPlane() is not None or len(wire.Edges) == 1 and type(wire.Edges[0].Curve).__name__ == "Line"
    except Exception:
        return False


def _near_itself(wire, reach):
    """True where a round bar of this radius along the wire might touch itself: a bend tighter than it, or two places
    nearer than its thickness that are far apart along the path."""
    import numpy

    length = wire.Length
    points, at, gone, before = [], [], 0.0, None
    for edge in wire.OrderedEdges:
        count = max(2, min(400, int(edge.Length / max(reach, length / 3000.0) * 2) + 2))
        curved = type(edge.Curve).__name__ != "Line"
        first, last = edge.FirstParameter, edge.LastParameter
        if curved:
            count = max(count, 24)
            for i in range(count):
                if edge.curvatureAt(first + (last - first) * i / (count - 1)) * reach > 1.0 - 1e-6:
                    return True
        found = edge.discretize(count)
        if points and (found[0] - before).Length > (found[-1] - before).Length:
            found.reverse()
        before = found[-1]
        for i, p in enumerate(found):
            points.append((p.x, p.y, p.z))
            at.append(gone + edge.Length * i / (count - 1))
        gone += edge.Length
    points, at = numpy.array(points), numpy.array(at)
    closed = wire.isClosed()
    step = max(length / 3000.0, reach / 2.0)
    for i in range(len(points)):
        far = numpy.abs(at - at[i])
        if closed:
            far = numpy.minimum(far, length - far)
        near = ((points - points[i]) ** 2).sum(axis=1) < (2.0 * reach + step) ** 2
        if (near & (far > math.pi * reach + step)).any():
            return True
    return False


class Picker:
    """Edges and faces chosen by words (code_words.EDGE_WORDS). Words that fit nothing are an error that says what
    there is: never another edge."""

    def __init__(self, shapes, shape):
        self.shapes, self.shape = shapes, shape
        self.low, self.high = shapes._exact(shape)
        self._sides, self._bends = None, {}

    def edges(self, text, near, what):
        """(only real edges: the line where a round face meets itself, or runs on smoothly, is none)"""
        found = [e for e in _unique(self.shape.Edges) if not e.Degenerated and self._bend(e)]
        return self._choose(found, text, near, what, "edge")

    def faces(self, text, near, what):
        return self._choose(list(self.shape.Faces), text, near, what, "face")

    def _choose(self, elements, text, near, what, kind):
        ways = [_terms(part, what, self.shapes.unit) for part in text.split(",")] if text.strip() else [[]]
        found = [e for e in elements if any(all(self._fits(e, t, kind) for t in way) for way in ways)]
        if not found:
            told = tr('{word}: no edge fits "{words}".', word=what, words=text.strip()) if kind == "edge" \
                else tr('{word}: no face fits "{words}".', word=what, words=text.strip())
            raise CodeError(told + " " + self._there(elements, kind))
        if near is not None:
            point = self.shapes.Part.Vertex(self.shapes.V(*near))
            by = sorted(((e.distToShape(point)[0], i) for i, e in enumerate(found)))
            if len(by) > 1 and by[1][0] - by[0][0] < 1e-6:
                raise CodeError(
                    tr("{word}: two edges are equally near to that point. Give a point on the one you mean.", word=what)
                    if kind == "edge" else
                    tr("{word}: two faces are equally near to that point. Give a point on the one you mean.", word=what))
            found = [found[by[0][1]]]
        return found

    def _there(self, elements, kind):
        """What there is, in the same words: so the next try fits."""
        counts = []
        for word in ("top", "bottom", "left", "right", "front", "back", "upright", "level", "round"):
            count = sum(1 for e in elements if self._fits(e, (False, word, None, None), kind))
            if count:
                counts.append("%s %d" % (word, count))
        many, sides = len(elements), ", ".join(counts)
        if not counts:
            return trn("There are {n} edges: none of the named sides.", "There are {n} edges: none of the named sides.",
                       many) if kind == "edge" else \
                trn("There are {n} faces: none of the named sides.", "There are {n} faces: none of the named sides.", many)
        return trn("There are {n} edges: {sides}.", "There are {n} edges: {sides}.", many, sides=sides) \
            if kind == "edge" else trn("There are {n} faces: {sides}.", "There are {n} faces: {sides}.", many, sides=sides)

    def _spread(self, element):
        """Its reach along x, y and z."""
        if element.ShapeType == "Edge":
            if type(element.Curve).__name__ == "Line":
                a, b = element.Vertexes[0].Point, element.Vertexes[-1].Point
                return (min(a.x, b.x), min(a.y, b.y), min(a.z, b.z)), (max(a.x, b.x), max(a.y, b.y), max(a.z, b.z))
            box = element.optimalBoundingBox(False, False)
            return (box.XMin, box.YMin, box.ZMin), (box.XMax, box.YMax, box.ZMax)
        return self.shapes._exact(element)

    def _fits(self, element, term, kind):
        turned, word, axis, value = term
        return self._holds(element, word, axis, value, kind) != turned

    def _holds(self, element, word, axis, value, kind):
        if word == "all":
            return True
        if word in words.SIDES:
            i, way = words.SIDES[word]
            low, high = self._spread(element)
            slack = max(AT, 1e-7 * (self.high[i] - self.low[i]))
            if way > 0:
                return low[i] > self.high[i] - slack
            return high[i] < self.low[i] + slack
        if word in ("=", "<", ">"):
            low, high = self._spread(element)
            if word == "=":
                return abs(low[axis] - value) < AT and abs(high[axis] - value) < AT
            return high[axis] < value + AT if word == "<" else low[axis] > value - AT
        if word == "level":
            low, high = self._spread(element)
            return high[2] - low[2] < AT
        shape_of = type(element.Curve if kind == "edge" else element.Surface).__name__
        if word in ("along", "upright"):
            axis = 2 if word == "upright" else axis
            if kind == "face":
                low, high = self._spread(element)
                return shape_of == "Plane" and abs(_normal(element)[axis]) < 1e-6 if word == "upright" else \
                    shape_of == "Plane" and abs(abs(_normal(element)[axis]) - 1.0) < 1e-9
            if not _straight(element):
                return False
            way = element.Vertexes[-1].Point - element.Vertexes[0].Point
            return abs(abs((way.x, way.y, way.z)[axis]) - way.Length) < 1e-7 * way.Length
        if word == "straight":
            return _straight(element) if kind == "edge" else shape_of == "Plane"
        if word == "round":
            return shape_of == "Circle" if kind == "edge" else shape_of in ("Cylinder", "Cone", "Sphere", "Toroid")
        if word == "curved":
            return not _straight(element) if kind == "edge" else shape_of != "Plane"
        if word in ("outside", "inside"):
            if kind == "face":
                raise CodeError(tr('"{word}" is a word for edges, not for faces.', word=word))
            return self._bend(element) == word
        raise CodeError(tr("{word} is not known.", word=word))

    def _bend(self, edge):
        """"outside" for an edge that sticks out, "inside" for one in a corner, "" for a smooth one or a seam."""
        key = edge.hashCode()
        for one, bend in self._bends.get(key, ()):
            if one.isSame(edge):
                return bend
        bend = self._look(edge)
        self._bends.setdefault(key, []).append((edge, bend))
        return bend

    def _look(self, edge):
        if self._sides is None:
            self._sides = {}
            for face in self.shape.Faces:
                for one in face.Edges:
                    self._sides.setdefault(one.hashCode(), []).append((one, face))
        faces = [face for one, face in self._sides.get(edge.hashCode(), []) if one.isSame(edge)]
        if len(faces) != 2 or faces[0].isSame(faces[1]):
            return ""
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
        a, b = (face.normalAt(*face.Surface.parameter(middle)) for face in faces)
        if a.cross(b).Length < 1e-3 and a.dot(b) > 0:
            return ""
        # out along one normal and back against the other: into the walls of a corner, into the air at an edge
        way = (a - b).normalize() * max(1e-4, min(0.01, edge.Length * 1e-3))
        solid = next((s for s in self.shape.Solids if any(edge.isSame(e) for e in s.Edges)), self.shape)
        within = [solid.isInside(point, 1e-9, True) for point in (middle + way, middle - way)]
        if within[0] == within[1]:
            return "inside" if within[0] else "outside"
        return "inside" if (faces[1].CenterOfMass - middle).dot(a) > 0 else "outside"


def _normal(face):
    u0, u1, v0, v1 = face.ParameterRange
    normal = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
    return normal.x, normal.y, normal.z


def _straight(edge):
    from . import edge_kind

    return edge_kind.is_straight(edge)


def _unique(edges):
    found, seen = [], {}
    for edge in edges:
        same = seen.setdefault(edge.hashCode(), [])
        if any(edge.isSame(one) for one in same):
            continue
        same.append(edge)
        found.append(edge)
    return found


def _terms(text, what, unit=1.0):
    """One group of words ("top round z=10") as [(turned round, word, axis, value)]."""
    import re

    found, turned = [], False
    text = re.sub(r"\s*([=<>])\s*", r"\1", text.strip().lower())
    pieces = text.split()
    if not pieces:
        raise CodeError(tr('{word}: a word is missing beside the comma in the choice of edges.', word=what))
    known = ["all", "along", "not", "upright", "level", "straight", "round", "curved", "outside", "inside"] + list(
        words.SIDES)
    at = 0
    while at < len(pieces):
        piece = words.EDGE_ALIKE.get(pieces[at], pieces[at])
        at += 1
        if not piece:  # ("top edges")
            if len(pieces) == 1:
                raise CodeError(tr('{word}: say which: "top", "upright", or "all".', word=what))
            continue
        if piece == "not":
            turned = not turned
            continue
        place = re.match(r"^([xyz])([=<>])([+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?)$", piece)
        if place:
            found.append((turned, place.group(2), "xyz".index(place.group(1)),
                          float(place.group(3)) * unit))
        elif piece == "along":
            if at >= len(pieces) or pieces[at] not in ("x", "y", "z"):
                raise CodeError(tr('{word}: along x, along y or along z.', word=what))
            found.append((turned, "along", "xyz".index(pieces[at]), None))
            at += 1
        elif piece in known:
            found.append((turned, piece, None, None))
        else:
            near = difflib.get_close_matches(piece[:30], list(known), 1, 0.6)
            told = tr('{word}: the word "{typed}" is not known.', word=what, typed=piece[:30])
            if near:
                told += " " + tr('Did you mean "{name}"?', name=near[0])
            raise CodeError(told + " " + tr("Known are: {directions}, z=10, x>5.", directions=", ".join(known)))
        turned = False
    if turned:
        raise CodeError(tr('{word}: a word is missing after "not".', word=what))
    return found
