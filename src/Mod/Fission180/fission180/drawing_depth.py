# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's Section Depth (Full / Slice / Distance) on TechDraw, and sections without
TechDraw's line across a cut hole (no Qt).

TechDraw cuts what the parent view shows and draws everything that lies behind the cut;
it has no depth. A Slice or Distance section keeps TechDraw's section (its cut faces and
hatching stay TechDraw's own) and switches off the lines that lie beyond the depth:

1. the parts TechDraw cuts are cut the same way, and what lies behind the cut is
   trimmed to the depth (Slice: a hair's breadth, so only the cut faces are left);
2. that trimmed copy is seen along the section's direction with hidden-line removal
   (TechDraw.projectEx, TechDraw's own algorithm), in the section's coordinates;
3. a line of the section that no line of the trimmed copy covers lies deeper: it is
   switched off with TechDraw's per-line format (visible = off), which the sheet, the
   PDF and the DXF all respect.

TechDraw also draws a line along a hole cut in half where the round face's seam (or the
join of its two halves) runs (Fusion draws none): a line of a straight section that only
such a seam covers, and no other edge of the parts, is switched off the same way.

A cut line with bends (drawing_bent.py) is worked out piece by piece: each run of the line
has its own depth behind it, and the line TechDraw draws where the cut jogs or folds in
the middle of cut material is switched off too (Fusion draws none).

The lines are worked out again when the section's lines or the parts change
(drawing.refresh calls refresh()).

    section.Fission180Depth        JSON {"mode", "value"}       (drawing.section_depth)
    section.Fission180DepthHidden  JSON [[index, x, y]...]: the lines switched off and
                                 their middles (getEdgeByIndex coordinates)

What they were worked out from is kept in memory only (a property written on every
first look would mark a design as changed just by opening its drawing): after opening,
the first look works them out again, and writes nothing when they are the same.
"""

import contextlib
import itertools
import json
import math

import FreeCAD as App

from . import drawing
from . import kept_shape, log, seam_edges, shape_box, shape_print, shape_read, warn

V = App.Vector
TOLERANCE = 0.05  # mm (unscaled) a line of the section may lie off a line of the copy
SAMPLES = (0.1, 0.3, 0.5, 0.7, 0.9)  # where along a line it is tested (not its ends)
FRONT = 0.001  # mm in front of the cut the trimmed copy starts
MAX_LINES = 4000  # a section with more lines than this is left whole (too slow)
SILHOUETTE = 0.05  # a seam whose face is this square to the view is the hole's outline


# ------------------------------------------------------------------ the parts
def _sources(section):
    """The parts TechDraw cuts: what the section's parent view shows."""
    parent = drawing._get(section, "BaseView", None)
    found = []
    if drawing.alive(parent):
        found = [s for s in getattr(parent, "Source", []) if drawing.alive(s)]
    return found or [s for s in getattr(section, "Source", []) if drawing.alive(s)]


def _whole(sources):
    import Part

    shapes = []
    for shape in map(shape_of, sources):
        if not shape.isNull():
            shapes.append(shape)
    return Part.makeCompound(shapes) if shapes else None


def _fingerprint(whole):
    if whole is None:
        return "none"
    box = shape_box.plain(whole)  # (not as it is drawn)
    try:
        volume = whole.Volume
    except Exception:
        volume = 0.0
    # (how the material lies: a boss moved towards the cut changes neither the volume, the box
    # nor the lines as they are seen, and went on being off, 2026-12-22)
    lies = []
    for solid in whole.Solids:
        try:
            c, m = solid.CenterOfMass, solid.MatrixOfInertia
            lies += [c.x, c.y, c.z, m.A11, m.A22, m.A33, m.A12, m.A13, m.A23]
        except Exception:
            pass
    lies += shape_print.marks(whole)  # (a bolt circle turned by half a step weighs the same)
    return " ".join("%.7g" % (round(n, 4) + 0.0) for n in lies if n != "?") + (
        " | %.4f %.4f %.4f %.4f %.4f %.4f %.4f"
    ) % (
        volume,
        box.XMin,
        box.YMin,
        box.ZMin,
        box.XMax,
        box.YMax,
        box.ZMax,
    )


# A number for each shape of each part: another number, another shape. Nothing is measured until a part has a new shape,
# and then only that part, before and after (the first look at a section of a big design measured every part exactly).
_NUMBERS = itertools.count(1)
_MARKS = kept_shape.Kept(lambda _shape: next(_NUMBERS), alike=lambda old, new: _fingerprint(old) == _fingerprint(new))


def _parts_mark(sources):
    """What a section is cut from, for "is it as it was?": the parts and where they stand ("": nothing)."""
    said = []
    for src in sources:
        number = _MARKS.of(src)
        if number is None:
            continue
        m = kept_shape.place(src).toMatrix().A
        at = [shape_print.steady(v, 4 if i % 4 == 3 else 7) for i, v in enumerate(m[:12])]
        said.append("%s:%d:%s" % (src.Name, number, ",".join("%.7g" % v for v in at)))
    return " ".join(said)


def _slab(section, size, back, front):
    """A box square to the section's cut: from `back` mm behind the cut to `front` in
    front of it (behind: away from the viewer)."""
    import Part

    normal = V(section.SectionNormal)
    normal.normalize()
    origin = V(section.SectionOrigin)
    box = Part.makeBox(size, size, back + front, V(-size / 2.0, -size / 2.0, -back))
    box.Placement = App.Placement(origin, App.Rotation(V(0, 0, 1), normal))
    return box


CLEAR = 1e-3  # mm: so far from a wall of the tool a part's box must be for the part to need no cut


def _walls(tool):
    """[(a point, the way out)] of a tool that is a plain box, else None."""
    import Part

    if len(tool.Faces) != 6 or len(tool.Vertexes) != 8:
        return None
    found, middle = [], tool.CenterOfMass
    for face in tool.Faces:
        if not isinstance(face.Surface, Part.Plane):
            return None
        at, out = face.Vertexes[0].Point, V(face.Surface.Axis)
        out.normalize()
        found.append((at, out if (at - middle).dot(out) > 0 else -out))
    return found


def _lies(solid, walls):
    """Where a part lies as to a tool's walls, by its box alone: "in", "out" or the walls that may go through it."""
    box = shape_box.plain(solid)  # (without triangles, so never too small)
    corners = [box.getPoint(i) for i in range(8)]
    through = []
    for at, out in walls:
        off = [(corner - at).dot(out) for corner in corners]
        if min(off) > CLEAR:
            return "out"
        if max(off) > -CLEAR:
            through.append((at, out))
    return through or "in"


_LOOK = {"shapes": None, "cuts": None, "spans": None}  # what was made, cut and measured, while one section is looked at


@contextlib.contextmanager
def one_look():
    """While a section is looked at, its parts are cut once and measured once: its depth, its hatching and the parts
    left whole each asked for the same again."""
    if _LOOK["cuts"] is not None:
        yield
        return
    _LOOK.update(shapes={}, cuts={}, spans=[])
    try:
        yield
    finally:
        _LOOK.update(shapes=None, cuts=None, spans=None)


def shape_of(source):
    """A part's shape where it stands in the design. (One made afresh is another shape to every "is it the same?".)"""
    from . import bodies

    known = _LOOK["shapes"]
    if known is not None and source.Name in known:
        return known[source.Name]
    try:
        shape = bodies.global_shape(source)
    except Exception:
        shape = source.Shape.copy()
    if known is not None:
        known[source.Name] = shape
    return shape


def _place_of(solid):
    return tuple(round(v, 9) for v in solid.Placement.Matrix.A[:12])


def _cut(solid, tool, walls):
    """The solids of a part within a tool. Where one wall alone goes through the part, any tool with that wall there
    cuts it the same, and what was cut in this look is taken again."""
    known = None
    if _LOOK["cuts"] is not None and walls and len(walls) == 1:
        at, out = walls[0]
        key = _place_of(solid), round(out.x, 9), round(out.y, 9), round(out.z, 9), round(at.dot(out), 9)
        known = _LOOK["cuts"].setdefault(key, [])
        for same, parts in known:
            if same.isPartner(solid):
                return parts
    part = solid.common(tool)
    parts = [] if part.isNull() else part.Solids
    if known is not None:
        known.append((solid, parts))
    return parts


def _common(whole, tool):
    import Part

    solids, walls = [], _walls(tool)
    for solid in whole.Solids:
        lies = _lies(solid, walls) if walls else None
        if lies == "in":
            solids.append(solid)
        if lies in ("in", "out"):
            continue
        try:
            solids += _cut(solid, tool, lies)
        except Exception as exc:
            warn("section depth: %s" % exc)
    return Part.makeCompound(solids) if solids else None


def meets(solid, normal, at):
    """False when a part's box lies clear of the plane `at` mm along `normal`: nothing to slice there."""
    box = shape_box.plain(solid)
    off = [box.getPoint(i).dot(normal) - at for i in range(8)]
    return min(off) < CLEAR and max(off) > -CLEAR


def spans(solids, ways):
    """[(lowest, highest)] of solids along two or three ways square to each other (exact, as TechDraw's AddOptimal)."""
    import Part

    ways = [V(*way) for way in ways]
    marks = [_place_of(s) for s in solids]
    for others, marked, frame, found in _LOOK["spans"] or ():
        if marked == marks and all(a.isPartner(b) for a, b in zip(others, solids)):
            told = []
            for way in ways:
                for own, (low, high) in zip(frame, found):
                    if abs(abs(own.dot(way)) - 1.0) < 1e-12:
                        told.append((low, high) if own.dot(way) > 0 else (-high, -low))
                        break
            if len(told) == len(ways):
                return told
    frame = [*ways[:2], ways[0].cross(ways[1])]
    rows = [(way.x, way.y, way.z, 0) for way in frame]
    turned = Part.makeCompound(solids).transformed(App.Matrix(*rows[0], *rows[1], *rows[2], 0, 0, 0, 1), True)
    box = turned.optimalBoundingBox(True, False)
    found = [(box.XMin, box.XMax), (box.YMin, box.YMax), (box.ZMin, box.ZMax)]
    if _LOOK["spans"] is not None:
        _LOOK["spans"].append((solids, marks, frame, found))
    return found[: len(ways)]


class _Frame:
    """The section's own coordinates: unscaled, +Y up, from the middle TechDraw centres
    the section on (the box of what lies behind the cut, seen its way)."""

    def __init__(self, section, behind):
        x, y, d = axes = drawing.axes_of(section)
        self.d = d
        self.matrix = App.Matrix(
            x[0], x[1], x[2], 0, y[0], y[1], y[2], 0, d[0], d[1], d[2], 0, 0, 0, 0, 1
        )
        across, height, deep = [(low + high) / 2.0 for low, high in spans(behind.Solids, axes)]
        self.middle = (across, height)
        self.depth = deep
        self.move = App.Matrix()
        self.move.move(V(-self.middle[0], -self.middle[1], 0))
        self.to_paper = self.move.multiply(self.matrix)

    def shape(self, shape):
        return shape.transformed(self.matrix, True).transformed(self.move, True)

    def point(self, p):
        q = self.move.multVec(self.matrix.multVec(V(p)))
        return V(q.x, q.y, 0)


_CENTRES = {}  # (document, section) -> (what it was worked out from, the centre)


def cut_centre(section):
    """The model point TechDraw centres a straight or offset section on (the middle of the box of
    what lies behind its cut, seen its way), or None. Kept until the parts or the cut
    change."""
    from . import drawing_bent
    from . import drawing_core as core

    sources = _sources(section)
    parts = _parts_mark(sources)
    if not parts:
        return None
    key = _key(section)
    bent = section.TypeId == drawing.COMPLEX
    line = [tuple(p) for p in drawing_bent.line_points(section)] if bent else []
    sig = "%s | %s %s %s %s %s" % (
        parts,
        line,
        tuple(section.SectionOrigin),
        tuple(section.SectionNormal),
        tuple(section.Direction),
        tuple(section.XDirection),
    )
    known = _CENTRES.get(key)
    if known is not None and known[0] == sig:
        return known[1]
    whole = _whole(sources)
    if bent:
        behind = drawing_bent.behind(section, whole)
    else:
        size = max(whole.BoundBox.DiagonalLength * 2.0, 10.0)
        behind = _common(whole, _slab(section, size, size, FRONT))
    if behind is None:
        return None
    frame = _Frame(section, behind)
    axes = drawing.axes_of(section)
    d = axes[2]
    lift = (d[0] * frame.depth, d[1] * frame.depth, d[2] * frame.depth)
    centre = core.to_model(axes, lift, frame.middle[0], frame.middle[1])
    _CENTRES[key] = (sig, centre)
    return centre


def _seen(flat):
    """The lines of a shape (already in the section's coordinates) seen along the
    section, hidden ones too, as TechDraw's hidden-line removal finds them."""
    import Part
    import TechDraw

    edges = []
    for group in TechDraw.projectEx(flat, V(0, 0, 1)):
        try:
            edges += group.Edges
        except Exception:
            pass
    return Part.makeCompound(edges)


def kept_lines(section, whole, frame, mode, value):
    """The lines of the parts behind the cut, trimmed to the depth, as the section sees
    them (a compound of edges in the section's coordinates)."""
    import Part

    size = max(whole.BoundBox.DiagonalLength * 2.0, 10.0)
    depth = drawing.SLICE_DEPTH if mode == "Slice" else max(value, drawing.SLICE_DEPTH)
    kept = _common(whole, _slab(section, size, depth, FRONT))
    if kept is None:
        return Part.makeCompound([])
    return _seen(frame.shape(kept))


# ------------------------------------------------------------------ seams of cut holes
def _same_cylinder(a, b):
    try:
        if abs(a.Radius - b.Radius) > 1e-6:
            return False
        axis = V(a.Axis)
        axis.normalize()
        other = V(b.Axis)
        other.normalize()
        if axis.cross(other).Length > 1e-6:
            return False
        rel = V(b.Center) - V(a.Center)
        return (rel - axis * rel.dot(axis)).Length < 1e-6
    except Exception:
        return False


def _smooth_join(solid, face, edge):
    """True when the round face goes on across this straight edge: its seam, or the join
    with another piece of the same cylinder (a boolean leaves such joins)."""
    import Part

    if seam_edges.is_seam(edge, face):
        return True
    try:
        faces = solid.ancestorsOfType(edge, Part.Face)
    except Exception:
        return False
    for other in faces:
        if other.isSame(face):
            continue
        if isinstance(other.Surface, Part.Cylinder) and _same_cylinder(face.Surface, other.Surface):
            return True
    return False


def _flat_edges(edges, frame):
    """Edges seen straight along the section (no hidden-line removal), as polylines in
    the section's coordinates: an array of their pieces, each (x, y, 0, x, y, 0)."""
    import numpy

    curve, points_of = shape_read.of("Curve", "Edge"), shape_read.of("discretize", "Edge")
    points, line = [], []  # all points in a row, and which line each belongs to
    for n, edge in enumerate(edges):
        try:
            straight = type(curve(edge)).__name__ in ("Line", "LineSegment")
            own = points_of(edge, Number=2 if straight else 24)
        except Exception:
            continue
        points += map(tuple, own)
        line += [n] * len(own)
    if not points:
        return numpy.zeros((0, 6))
    a = frame.to_paper.A
    across, up = numpy.array([a[0:3], a[4:7]]), (a[3], a[7])
    flat, line = numpy.array(points) @ across.T + up, numpy.array(line)
    # (points that fall on the one before are left out: an edge seen from its end is no line)
    step = numpy.hypot(*(flat[1:] - flat[:-1]).T)
    short = (step <= 1e-7) & (line[1:] == line[:-1])
    keep = numpy.ones(len(flat), bool)
    for first, end in numpy.searchsorted(line, [(n, n + 1) for n in numpy.unique(line[1:][short])]):
        last = first
        for i in range(first + 1, end):
            if math.hypot(flat[i, 0] - flat[last, 0], flat[i, 1] - flat[last, 1]) <= 1e-7:
                keep[i] = False
            else:
                last = i
    flat, line = flat[keep], line[keep]
    joined = line[1:] == line[:-1]
    found = numpy.zeros((int(joined.sum()), 6))
    found[:, 0:2], found[:, 3:5] = flat[:-1][joined], flat[1:][joined]
    return found


def seam_lines(solids, frame):
    """(seams, others): what lies behind the cut seen along the section, in its coordinates
    (_flat_edges): the straight seams and joins of round faces that do not stand at
    the face's outline (those make TechDraw's line across a cut hole), and every other
    edge of the parts."""
    import Part

    seams = []
    others = []
    seen = set()
    d = V(*frame.d)
    surface_of, edges_of, code = shape_read.of("Surface", "Face"), shape_read.of("Edges"), shape_read.of("hashCode")
    for solid, face in ((solid, face) for solid in solids for face in solid.Faces):
        surface = surface_of(face)
        round_face = isinstance(surface, Part.Cylinder)
        for edge in edges_of(face):
            key = code(edge)
            if key in seen:
                continue
            seen.add(key)
            seam = False
            if (
                round_face
                and isinstance(edge.Curve, Part.Line)
                and _smooth_join(solid, face, edge)
            ):
                m = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
                axis = V(surface.Axis)
                axis.normalize()
                rel = m - V(surface.Center)
                normal = rel - axis * rel.dot(axis)
                if normal.Length > 1e-9:
                    normal.normalize()
                    seam = abs(normal.dot(d)) > SILHOUETTE
            (seams if seam else others).append(edge)
    return _flat_edges(seams, frame), _flat_edges(others, frame)


# ------------------------------------------------------------------ the section's lines
def section_lines(section):
    """[(index, edge)] of the section's own lines (its cosmetic lines left out), as
    getEdgeByIndex gives them (unscaled, from the section's middle)."""
    from . import drawing_drawn

    def work():
        found = []
        i = 0
        # (a turned section's edges come turned, drawing.unturned: none was within the depth)
        while i < MAX_LINES + 1:
            try:
                edge = section.getEdgeByIndex(i)
            except Exception:
                break
            if edge is None:
                break
            found.append((i, drawing.unturned(section, edge)))
            i += 1
        return found

    drawn = drawing_drawn.of(section)
    found = work() if drawn is None else list(drawn.keep("by index", work))
    # TechDraw lists the lines added to a view after its own, and goes on listing those taken off
    # (or taken back by an undo) until it has drawn the view again: they looked like lines of
    # the part meanwhile, and the depth and the hatching were worked out from them.
    while found and drawing.is_added(section, "Edge%d" % found[-1][0], found[-1][1]):
        found.pop()
    return found


def take_off(view, tags):
    """Remove added lines of a view. True when there were any (draw_again then)."""
    gone = False
    for tag in tags:
        try:
            view.removeCosmeticEdge(tag)
            gone = True
        except Exception:
            pass
    return gone


def draw_again(view, gone):
    """Have TechDraw draw a view whose added lines changed. gone: some were taken off; it shows
    them until it has drawn the view, and drops a recompute that comes while it is still drawing,
    so with the window drawing_ui asks until it did (recompute_stale). Lines that were only added
    are in the view's drawing already (TechDraw's makeCosmeticLine): finding all its other lines
    once more would change nothing, and takes most of a minute for a big design. A change of the
    view that is not drawn yet (another scale, hidden lines switched on) is drawn now all the same."""
    from . import drawing_drawn

    if not gone and not drawing_drawn.waits(view):
        drawing_drawn.nothing_to_draw(view)
        return
    if App.GuiUp:
        from . import drawing_exploded

        drawing_exploded.STALE.add((view.Document.Name, view.Name))
    try:
        view.recompute()
    except Exception as exc:
        log("%s not drawn again: %s" % (view.Label, exc))


def _signature(lines):
    total = 0.0
    for _i, edge in lines:
        try:
            a, b = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
            total += round(a.x, 3) + 3 * round(a.y, 3) + 5 * round(b.x, 3) + 7 * round(b.y, 3)
        except Exception:
            pass
    return "%d %.3f" % (len(lines), total)


def _middle(edge):
    p = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    return p.x, p.y


class _Near:
    """Lines sorted into a grid of cells by their boxes (grown by TOLERANCE): a point is measured to
    those of its cell only, a straight one by plain sums. `compound`: edges; `pieces`: arrays of straight
    ones (_flat_edges). (Wave 8, ai-drawing: a point measured against the whole compound with
    distToShape took about 20 ms, so a section with a few hundred lines took seconds and one of a big
    assembly many minutes. Read out of FreeCAD's edges one by one the pieces of a big design took a
    minute; as numbers they take a moment.)"""

    CELLS = 64

    def __init__(self, compound=None, pieces=()):
        import numpy

        edges = list(compound.Edges) if compound is not None else []
        curve, ends = shape_read.of("Curve", "Edge"), shape_read.of("Vertexes")
        straight, self.curved = [], []
        for edge in edges:
            if type(curve(edge)).__name__ in ("Line", "LineSegment"):
                corners = ends(edge)
                straight.append((*corners[0].Point, *corners[-1].Point))
            else:
                self.curved.append(edge)
        lines = numpy.concatenate([numpy.array(straight).reshape(-1, 6), *pieces])
        self.lines, self.any = lines, bool(len(lines) or self.curved)
        if not self.any:
            return
        boxes = [edge.BoundBox for edge in self.curved]
        boxes = numpy.array([(b.XMin, b.YMin, b.XMax, b.YMax) for b in boxes]).reshape(-1, 4)
        low = numpy.concatenate([numpy.minimum(lines[:, 0:2], lines[:, 3:5]), boxes[:, 0:2]]) - TOLERANCE
        high = numpy.concatenate([numpy.maximum(lines[:, 0:2], lines[:, 3:5]), boxes[:, 2:4]]) + TOLERANCE
        self.low, self.high, self.origin = low, high, low.min(0)
        self.size = max(*((high.max(0) - self.origin) / self.CELLS), 4.0 * TOLERANCE)
        first = ((low - self.origin) // self.size).astype(int)
        wide = ((high - self.origin) // self.size).astype(int) - first + 1
        count = wide.prod(1)
        which = numpy.repeat(numpy.arange(len(low)), count)
        step = numpy.arange(len(which)) - numpy.repeat(count.cumsum() - count, count)
        tall = wide[which, 1]
        cell = (first[which, 0] + step // tall) * (self.CELLS + 2) + first[which, 1] + step % tall
        order = numpy.argsort(cell, kind="stable")
        self.cell, self.which = cell[order], which[order]

    def gap(self, x, y):
        """The distance from the point (x, y, 0) to the nearest line near it (inf: none)."""
        import Part
        import numpy

        best = float("inf")
        if not self.any:
            return best
        i, j = int((x - self.origin[0]) // self.size), int((y - self.origin[1]) // self.size)
        if not (0 <= i <= self.CELLS + 1 and 0 <= j <= self.CELLS + 1):
            return best
        cell = i * (self.CELLS + 2) + j
        near = self.which[slice(*numpy.searchsorted(self.cell, (cell, cell + 1)))]
        at = numpy.array((x, y))
        near = near[((self.low[near] <= at) & (at <= self.high[near])).all(1)]
        straight = self.lines[near[near < len(self.lines)]]
        if len(straight):
            a, way = straight[:, :3], straight[:, 3:] - straight[:, :3]
            off = numpy.array((x, y, 0.0)) - a
            length = (way * way).sum(1)
            t = numpy.where(length < 1e-24, 0.0, (off * way).sum(1) / numpy.maximum(length, 1e-24)).clip(0.0, 1.0)
            best = float(numpy.sqrt(((off - way * t[:, None]) ** 2).sum(1).min()))
        for n in near[near >= len(self.lines)]:
            if best <= TOLERANCE:
                break
            best = min(best, Part.Vertex(V(x, y, 0)).distToShape(self.curved[n - len(self.lines)])[0])
        return best


def _covered(edge, lines, flip):
    """True when `lines` (a _Near) run along the whole of `edge`."""
    if lines is None or not lines.any:
        return False
    first, last = edge.FirstParameter, edge.LastParameter
    for t in SAMPLES:
        p = edge.valueAt(first + (last - first) * t)
        try:
            gap = lines.gap(p.x, flip * p.y)
        except Exception:
            return True
        if gap > TOLERANCE:
            return False
    return True


def _flip(lines, reference):
    """Which way up the section's lines come (+1: as the parts' lines, -1: mirrored):
    the way that more of them are covered (tried on the first 40)."""
    if reference is None or not reference.any:
        return 1.0
    probe = lines[:40]
    return min(
        (1.0, -1.0), key=lambda f: sum(1 for _i, e in probe if not _covered(e, reference, f))
    )


def hidden_lines(section, lines, whole, mode, value):
    """{index: edge} of the section's lines to switch off: deeper than its depth, or only
    on a cut hole's seam."""
    size = max(whole.BoundBox.DiagonalLength * 2.0, 10.0)
    behind = _common(whole, _slab(section, size, size, FRONT))
    if behind is None:
        return {}
    frame = _Frame(section, behind)
    seams, others = seam_lines(behind.Solids, frame)
    flip = _flip(lines, _Near(pieces=(others, seams)))
    seams = _Near(pieces=(seams,))
    others = _Near(pieces=(others,)) if seams.any else None  # (asked only about lines on a seam)
    hidden = {}
    if mode != "Full":
        kept = _Near(kept_lines(section, whole, frame, mode, value))
        deeper = {i: e for i, e in lines if not _covered(e, kept, flip)}
        if len(deeper) == len(lines):
            # nothing of the copy covers any line: something is off (do no harm)
            warn("section depth of %s: no line lies within the depth" % section.Label)
        else:
            hidden.update(deeper)
    if seams.any:
        for i, e in lines:
            if i not in hidden and _covered(e, seams, flip) and not _covered(e, others, flip):
                hidden[i] = e
    return hidden


# ------------------------------------------------------------------ keeping it up to date
def stored(section):
    try:
        return json.loads(drawing._get(section, "Fission180DepthHidden", "") or "[]")
    except ValueError:
        return []


_SIGNATURES = {}  # (document, section) -> what its lines were worked out from


def _key(section):
    doc = section.Document
    return (getattr(doc, "Uid", "") or doc.Name, section.Name)


def signature(section):
    """What the section's switched-off lines were last worked out from ("" not yet)."""
    return _SIGNATURES.get(_key(section), "")


def _apply(section, hidden, data):
    """Switch off exactly the lines `hidden` ({index: edge}); writes nothing when that is
    what is stored already. True when it changed."""
    if data == stored(section):
        return False
    try:
        section.clearGeomFormats()
    except Exception:
        pass
    for i in sorted(hidden):
        section.formatGeometricEdge(i, 1, 0.35, (0.0, 0.0, 0.0), 0)
    drawing._add(section, "App::PropertyString", "Fission180DepthHidden", json.dumps(data))
    _repaint(section)
    return True


def clear(section):
    """Every line of the section shows again."""
    _SIGNATURES.pop(_key(section), None)
    return _apply(section, {}, [])


def _repaint(section):
    try:
        section.requestPaint()
    except Exception:
        pass


def refresh(section, force=False):
    """Switch off a section's lines beyond its depth and on cut holes' seams
    (again when its lines or the parts changed). True when what shows changed."""
    if not drawing.is_section(section):
        return False
    bent = section.TypeId == drawing.COMPLEX
    if section.TypeId != drawing.SECTION and not bent:
        return clear(section)
    mode, value = drawing.section_depth(section)
    lines = section_lines(section)
    if not lines:
        return False  # TechDraw has not drawn it yet: the next look does it
    if len(lines) > MAX_LINES:
        warn("section %s has too many lines to look through" % section.Label)
        return clear(section)
    sources = _sources(section)
    parts = _parts_mark(sources)
    if not parts:
        return False
    sig = "%s %g | %s | %s" % (mode, value, _signature(lines), parts)
    from . import drawing_cut

    sig += " | %s %s" % (drawing_cut.uncut_names(section), bool(section.HardHidden))
    if bent:
        from . import drawing_bent

        sig += " | %s" % [tuple(p) for p in drawing_bent.line_points(section)]
    if not force and sig == signature(section):
        return False
    whole = _whole(sources)
    try:
        if bent:
            hidden = drawing_bent.hidden_lines(section, lines, whole, mode, value)
        else:
            hidden = hidden_lines(section, lines, whole, mode, value)
        more, extra = drawing_cut.whole_parts(section, lines, hidden, mode, value)
        hidden.update(more)
        drawing_cut.set_extra(section, extra)
    except Exception as exc:
        drawing_cut.set_extra(section, [])
        # (do no harm: every line shows, the next change tries again)
        # (a bent section moved to its line's other side has TechDraw's old lines for a moment:
        # nothing is wrong, the look after TechDraw's next drawing finds them)
        from . import drawing_bent

        say = log if isinstance(exc, drawing_bent.NotFound) else warn
        say("lines of %s: %s" % (section.Label, exc))
        hidden = {}
    data = [[i] + [round(c, 4) for c in _middle(e)] for i, e in sorted(hidden.items())]
    changed = _apply(section, hidden, data)
    _SIGNATURES[_key(section)] = sig
    if changed:
        log(
            "section %s (depth %s): %d of %d lines switched off"
            % (
                section.Label,
                mode if mode != "Distance" else "%g mm" % value,
                len(hidden),
                len(lines),
            )
        )
    return changed


def is_hidden(section, edge, scale):
    """True when a line of the section (getVisibleEdges(True) / getHiddenEdges(True):
    scaled, +Y up) is one switched off (for the DXF)."""
    data = stored(section)
    if not data:
        return False
    try:
        mx, my = _middle(drawing.unturned(section, edge))
    except Exception:
        return False
    # (getEdgeByIndex gives the same lines unscaled, the same way up)
    s = scale or 1.0
    for item in data:
        if len(item) >= 3 and abs(mx / s - item[1]) < 1e-3 and abs(my / s - item[2]) < 1e-3:
            return True
    return False
