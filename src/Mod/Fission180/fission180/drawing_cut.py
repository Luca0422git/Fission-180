# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a section view cuts, part by part (no Qt): Fusion's Objects to Cut, a hatching of its
own for every part, and the hatching of a detail view made from a section.

Objects to Cut: a screw, a nut, a pin or a shaft is drawn whole in a section, as drafting
standards ask (ISO 128-3, ASME Y14.3) and as Fusion's dialog offers; its fasteners start unticked. TechDraw
cuts everything its parent view shows. Its lines are compared with what the section should
show (the other parts cut, the whole parts whole, hidden lines removed): lines that belong to the
cut screw are switched off (drawing_depth does that), the missing ones are drawn on the view.

Hatching: TechDraw hatches every cut face alike, so two parts that touch look like one. Where a
section cuts more than one part, has a bent cut line or leaves a part whole, Fission 180 draws the
hatch lines itself: one angle and spacing per part (the same for copies of one part), none on
faces too thin to hold it. A plain section of one part keeps TechDraw's own hatching.

A detail view gets what its parent has inside its circle and TechDraw does not take over: a
section's hatching (as wide apart on the paper), its whole parts and thread lines; and it leaves
out the lines its section leaves out.

    section.Fission180Uncut   names of the bodies drawn whole ([]: all are cut)
    section.Fission180Hatched the Hatch box (TechDraw's CutSurfaceDisplay is Hide under our own)
    view.Fission180CutTags    the lines drawn here
    view.Fission180CutKey     what they were worked out from
"""

import json
import math

import FreeCAD as App

from . import drawing, drawing_added, drawing_bent
from . import drawing_core as core
from . import drawing_depth as depth
from . import log, shape_id
from .i18n import tr

V = App.Vector
UNCUT, HATCHED = "Fission180Uncut", "Fission180Hatched"
TAGS, KEY = "Fission180CutTags", "Fission180CutKey"
STYLES = ((45.0, 4.0), (135.0, 4.0), (45.0, 2.5), (135.0, 2.5), (30.0, 3.3), (120.0, 3.3),
          (60.0, 3.0), (150.0, 3.0))  # fmt: skip
THIN_FACE = 1.0  # mm on the paper: a cut face no wider than this is left without hatching
MOST_LINES = 3000  # hatch lines on one view; beyond this TechDraw's own hatching is used
OUTLINE = 0.7  # mm: a visible line (TechDraw's thick line)
# standard parts that are cut like any part (a bearing's rings are what a section is for)
CUT_HARDWARE = ("as568", "oring", "bearing", "insert", "magnet", "standoff", "spacer")


# ------------------------------------------------------------------ which parts
def parts_of(view):
    """[{"key", "label", "bodies", "fastener"}] of the parts a section's parent shows: one row
    per part, copies of one part together, in the parts list's order."""
    rows = []
    for source in _sources(view):
        key, label = _part_of(source)
        row = next((r for r in rows if r["key"] == key), None)
        if row is None:
            row = {"key": key, "label": label, "bodies": [], "fastener": is_fastener(source)}
            rows.append(row)
        row["bodies"].append(source)
    return rows


def _sources(view):
    if drawing.is_section(view):
        return depth._sources(view)
    return drawing._view_sources(view)


def _part_of(source):
    try:
        entry = drawing.components_of([source])[0]
        return "%s|%s" % (entry["name"], entry["material"]), entry["name"]  # stays-english (a key)
    except Exception:
        return source.Name, source.Label


def is_fastener(source):
    """A screw, nut, washer, pin or key put in by Insert Hardware (or a copy of one)."""
    from . import hardware, instances

    body = source
    for _ in range(5):
        step = next((o for o in getattr(body, "Group", []) or [] if hardware.is_hardware(o)), None)
        if step is not None:
            standard = str(hardware.load_meta(step).get("standard", "")).lower()
            return not standard.startswith(CUT_HARDWARE)
        try:
            body = instances.source_body(body)
        except Exception:
            body = None
        if body is None:
            return False
    return False


def uncut_names(section):
    return [n for n in drawing._get(section, UNCUT, []) or []]


def set_uncut(section, names):
    """Which bodies a section leaves whole (Fusion: unticked under Objects to Cut)."""
    known = [s.Name for s in _sources(section)]
    names = [n for n in known if n in set(names)]
    if len(names) == len(known) and known:
        raise drawing.DrawingError(tr("Leave at least one part ticked: the section cuts it."))
    drawing._add(section, "App::PropertyStringList", UNCUT, names)
    depth.refresh(section, force=True)
    refresh(section)
    return names


def start_uncut(section):
    """A new section leaves the fasteners whole (Fusion: they start unticked), unless it shows
    nothing else."""
    names = [s.Name for s in _sources(section) if is_fastener(s)]
    if names and len(names) < len(_sources(section)):
        drawing._add(section, "App::PropertyStringList", UNCUT, names)


# ------------------------------------------------------------------ the Hatch box
def hatched(section):
    own = drawing._get(section, HATCHED, None)
    if own is not None:
        return bool(own)
    return drawing._get(section, "CutSurfaceDisplay", "") != "Hide"


def set_hatched(section, on):
    drawing._add(section, "App::PropertyBool", HATCHED, bool(on))
    if on:
        drawing._hatch(section)
    else:
        section.CutSurfaceDisplay = "Hide"
    refresh(section)


# ------------------------------------------------------------------ the runs of the cut
def _pieces(section, whole):
    if section.TypeId == drawing.COMPLEX:
        return drawing_bent._pieces_of(section, whole)
    b = drawing_bent._unit(section.SectionNormal) * -1.0
    p = drawing_bent._parent_way(section)
    piece = drawing_bent._Piece(p.cross(b), p, b, V(section.SectionOrigin).dot(b), None, None)
    piece.solids = piece.cut(whole)
    return [piece] if piece.solids else []


def _crosses(piece, shape):
    """Whether a run's cut plane goes through a part (within the run)."""
    probe = V(piece.b) * piece.n0
    if not depth.meets(shape, piece.b, piece.n0):
        return False
    try:
        for wire in shape.slice(piece.b, piece.n0):
            at = wire.BoundBox.Center.dot(piece.t)
            if (piece.lo is None or at > piece.lo) and (piece.hi is None or at < piece.hi):
                return True
    except Exception as exc:
        log("section parts: %s %s" % (probe, exc))
    return False


def cut_faces(section):
    """[(part key, body name, face)] of the faces a section cuts, in its own coordinates; the
    parts left whole have none."""
    import Part

    whole = depth._whole(_sources(section))
    pieces = _pieces(section, whole) if whole is not None else []
    if not pieces:
        return []
    drawing_bent._lay_out(section, pieces, depth.section_lines(section))
    skip = set(uncut_names(section))
    found, masks = [], []
    for source in _sources(section):
        shape = depth.shape_of(source)
        key = _part_of(source)[0]
        for piece in pieces:
            if piece.uncut:
                continue
            for solid in piece.cut(shape):
                at = piece.n0 + drawing_bent.EPS
                wires = depth.meets(solid, piece.b, at) and solid.slice(piece.b, at)
                if wires:
                    faces = piece.shape(Part.makeFace(wires, "Part::FaceMakerBullseye")).Faces
                    if source.Name in skip:
                        masks += faces
                    else:
                        found += [(key, source.Name, f) for f in faces]
    if not masks:
        return found
    # (a whole screw lies over the thread it is in, whose groove is not in the solid: the
    # hatching round it ran into the screw)
    out = []
    for key, name, face in found:
        near = [m for m in masks if m.BoundBox.intersect(face.BoundBox)]
        if near:
            out += [(key, name, f) for f in face.cut(near).Faces]
        else:
            out.append((key, name, face))
    return out


# ------------------------------------------------------------------ parts left whole
def whole_parts(section, lines, hidden, mode, value):
    """({index: edge} more lines to switch off, [edges] to draw) so that the parts not cut show
    whole. lines: drawing_depth.section_lines; hidden: what is off already."""
    import Part
    import TechDraw

    names = set(uncut_names(section))
    if not names:
        return {}, []
    sources = _sources(section)
    whole = depth._whole(sources)
    pieces = _pieces(section, whole) if whole is not None else []
    if not pieces:
        return {}, []
    along, up = drawing_bent._lay_out(section, pieces, lines)
    del along, up
    deep = None
    if mode != "Full":
        deep = drawing.SLICE_DEPTH if mode == "Slice" else max(value, drawing.SLICE_DEPTH)
    flat, crossed = [], False
    for source in sources:
        shape = depth.shape_of(source)
        for piece in pieces:
            if source.Name in names and not piece.uncut and _crosses(piece, shape):
                flat += [piece.shape(s) for s in shape.Solids]
                crossed = True
                if section.TypeId != drawing.COMPLEX or not drawing_bent._is_aligned(section):
                    break  # (whole: once, not once per run)
            elif not (piece.uncut and mode == "Slice"):
                flat += [piece.shape(s) for s in piece.cut(shape, deep)]
    if not crossed or not flat:
        return {}, []
    groups = [
        g.Edges if g is not None else []
        for g in TechDraw.projectEx(Part.makeCompound(flat), V(0, 0, 1))
    ]
    groups += [[]] * (10 - len(groups))
    smooth = bool(section.SmoothVisible)
    seen = groups[0] + groups[3] + (groups[1] if smooth else [])
    behind = groups[5] + groups[8] + (groups[6] if section.SmoothHidden else [])
    want = depth._Near(Part.makeCompound(seen + (behind if section.HardHidden else [])))
    flip = depth._flip(lines, want)
    off = {i: e for i, e in lines if i not in hidden and not depth._covered(e, want, flip)}
    kept = [_flipped(e, flip) for i, e in lines if i not in hidden and i not in off]
    kept = depth._Near(Part.makeCompound(kept)) if kept else None
    gone = [_flipped(e, flip) for e in hidden.values()]
    gone = depth._Near(Part.makeCompound(gone)) if gone else None
    add = []
    for edge in seen:
        if edge.Length < 1e-3 or depth._covered(edge, kept, 1.0) or depth._covered(edge, gone, 1.0):
            continue
        add.append(_flipped(edge, flip))
    return off, add


def _flipped(edge, flip):
    if flip > 0:
        return edge
    return edge.mirror(V(0, 0, 0), V(0, 1, 0))


# ------------------------------------------------------------------ hatching
def _own(section):
    """Whether Fission 180 hatches this section itself (see the module's text)."""
    if section.TypeId == drawing.COMPLEX or uncut_names(section):
        return True
    return len(_sources(section)) > 1


def hatch_styles(section):
    """{part key: (angle, spacing)}: another one for every part the section shows."""
    keys = [row["key"] for row in parts_of(section)]
    return {key: STYLES[i % len(STYLES)] for i, key in enumerate(keys)}


def hatch_segments(section, scale, clip=None, faces=None):
    """[(x1, y1, x2, y2)] of a section's hatching in its unscaled coordinates, spaced for
    paper at `scale`; clip: ((x, y), radius) keeps what lies inside a circle."""
    import Part

    styles = hatch_styles(section)
    out = []
    for key, _name, face in faces if faces is not None else cut_faces(section):
        width = 2.0 * face.Area / max(sum(w.Length for w in face.Wires), 1e-9)
        if width * scale < THIN_FACE:
            continue  # (a gasket, a sheet: hatching would be a black bar)
        if clip is not None:
            (cx, cy), radius = clip
            ring = Part.Face(Part.Wire(Part.makeCircle(radius, V(cx, cy, face.BoundBox.Center.z))))
            face = face.common(ring)
            if not face.Faces:
                continue
        angle, spacing = styles.get(key, STYLES[0])
        box = face.BoundBox
        z = (box.ZMin + box.ZMax) / 2.0
        rows = core.hatch_lines((box.XMin, box.YMin, box.XMax, box.YMax), spacing / scale, angle)
        if not rows:
            continue
        if len(rows) + len(out) > MOST_LINES:
            return None
        family = Part.makeCompound(
            [Part.makeLine(V(a[0], a[1], z), V(b[0], b[1], z)) for a, b in rows]
        )
        for edge in face.common(family).Edges:
            p, q = edge.Vertexes[0].Point, edge.Vertexes[-1].Point
            if (q - p).Length > 1e-6:
                out.append((p.x, p.y, q.x, q.y))
    return out


# ------------------------------------------------------------------ on the view
def _made_from(section, view, more):
    shapes = [(s.Name, shape_id.of(s.Shape), str(s.getGlobalPlacement())) for s in _sources(section)]
    look = [
        section.TypeId,
        tuple(drawing._get(section, "SectionOrigin", None) or ()),
        tuple(drawing._get(section, "SectionNormal", None) or ()),
        str(drawing._get(section, "Fission180Points", "")),
        round(drawing.scale_of(view) or 1.0, 6),
        uncut_names(section),
        hatched(section),
    ]
    return shapes, repr((look, more))


_KNOWN = {}  # (document, view) -> (what it was worked out from, its lines)


def _curve_lines(edge):
    """[(x1, y1, x2, y2)] of an edge: one for a straight one, short ones along a curve."""
    import Part

    if isinstance(edge.Curve, (Part.Line, Part.LineSegment)):
        points = [edge.Vertexes[0].Point, edge.Vertexes[-1].Point]
    else:
        points = edge.discretize(Number=max(8, min(48, int(edge.Length / 0.5))))
    return [(p.x, p.y, q.x, q.y) for p, q in zip(points, points[1:])]


def lines_for(view):
    """[(x1, y1, x2, y2, weight, style)] this module draws on a section, or on a detail view:
    its parent's hatching, whole parts and thread lines, which TechDraw does not take over.
    None when TechDraw has not drawn what they come from."""
    if view.TypeId == drawing.DETAIL:
        return _detail_lines(view)
    if not depth.section_lines(view):
        return None
    out = [tuple(line) + (OUTLINE, 1) for line in _EXTRA.get(_key(view), [])]
    if hatched(view) and _own(view):
        out += _hatch_rows(view, view, None)
    return out


def _hatch_rows(section, view, clip):
    rows = hatch_segments(section, drawing.scale_of(view) or 1.0, clip)
    if rows is None:
        log("%s: too many hatch lines, left out" % view.Label)
        return []
    return [tuple(row) + (core_weight(), 1) for row in rows]


def _detail_lines(view):
    from . import drawing_holenote, drawing_threads

    parent = view.BaseView
    if not drawing.has_geometry(parent):
        return None
    centre, radius = (view.AnchorPoint.x, view.AnchorPoint.y), drawing._value(view.Radius)
    lines, hatch = [], []
    if drawing.is_section(parent):
        lines += [tuple(line) + (OUTLINE, 1) for line in _EXTRA.get(_key(parent), [])]
        if hatched(parent):
            hatch = _hatch_rows(parent, view, (centre, radius))
    if drawing_threads.shown(parent):
        for x1, y1, x2, y2, style, weight in drawing_threads.side_lines(parent):
            lines.append((x1, y1, x2, y2, weight, style))
        page = drawing.page_of(view)
        asme = page is not None and drawing.standard_of(page) == "ASME"
        for u, v, r, _internal in drawing_holenote.thread_circles(parent):
            # (ISO: three quarters of a circle, its gap up and right; ASME: a dashed one)
            steps, turn, first = (48, 360.0, 0.0) if asme else (36, 270.0, 90.0)
            spots = [math.radians(first + turn * k / steps) for k in range(steps + 1)]
            spots = [(u + r * math.cos(t), v + r * math.sin(t)) for t in spots]
            for k, (p, q) in enumerate(zip(spots, spots[1:])):
                if not asme or k % 2 == 0:
                    lines.append(p + q + (drawing_threads.THIN, 1))
    kept = [c for c in (_clipped(line, centre, radius) for line in lines) if c is not None]
    dx, dy = centre
    return [(x1 - dx, y1 - dy, x2 - dx, y2 - dy, w, st) for x1, y1, x2, y2, w, st in kept + hatch]


def _clipped(line, centre, radius):
    """What of a line lies inside a circle, or None."""
    x1, y1, x2, y2 = (
        line[0] - centre[0],
        line[1] - centre[1],
        line[2] - centre[0],
        line[3] - centre[1],
    )
    dx, dy = x2 - x1, y2 - y1
    a = dx * dx + dy * dy
    if a < 1e-12:
        return None
    b, c = x1 * dx + y1 * dy, x1 * x1 + y1 * y1 - radius * radius
    root = b * b - a * c
    if root <= 0.0:
        return None
    root = math.sqrt(root)
    t0, t1 = max(0.0, (-b - root) / a), min(1.0, (-b + root) / a)
    if (t1 - t0) * math.sqrt(a) < 1e-3:
        return None
    ends = [centre[0] + x1 + dx * t0, centre[1] + y1 + dy * t0]
    ends += [centre[0] + x1 + dx * t1, centre[1] + y1 + dy * t1]
    return tuple(ends) + tuple(line[4:])


def _switch_off(detail):
    """A detail of a section leaves out what its section leaves out (lines beyond its depth, of
    a screw that is not cut). True when it changed."""
    import Part

    section = detail.BaseView
    if not drawing.is_section(section):
        return False
    off = {item[0] for item in depth.stored(section)}
    if not off:
        return depth.clear(detail) if depth.stored(detail) else False
    rows = [(i, e) for i, e in depth.section_lines(section)]
    move = V(-detail.AnchorPoint.x, -detail.AnchorPoint.y, 0)
    lines = depth.section_lines(detail)
    if not rows or not lines:
        return False

    def moved(edges):
        out = []
        for edge in edges:
            edge = edge.copy()
            edge.translate(move)
            out.append(edge)
        return depth._Near(Part.makeCompound(out)) if out else None

    gone, kept = moved([e for i, e in rows if i in off]), moved(
        [e for i, e in rows if i not in off]
    )
    hidden = {
        i: e for i, e in lines if depth._covered(e, gone, 1.0) and not depth._covered(e, kept, 1.0)
    }
    data = [[i] + [round(c, 4) for c in depth._middle(e)] for i, e in sorted(hidden.items())]
    return depth._apply(detail, hidden, data)


def core_weight():
    from . import drawing_breakout

    return drawing_breakout.HATCH_WIDTH


_EXTRA = {}  # (document, section) -> the lines of the parts left whole (drawing_depth.refresh)


def _key(view):
    return (view.Document.Name, view.Name)


def set_extra(section, edges):
    _EXTRA[_key(section)] = [line for edge in edges for line in _curve_lines(edge)]


def _any_order(text):
    """Stored lines whatever their order and direction: those follow how FreeCAD happened to cut the part."""
    try:
        return sorted((*sorted((tuple(line[:2]), tuple(line[2:4]))), *line[4:]) for line in json.loads(text))
    except (TypeError, ValueError):
        return None


def refresh(view):
    """Draw a section's own hatching and its whole parts, or a detail's hatching, again when
    what they come from changed. True when the view changed."""
    detail = view.TypeId == drawing.DETAIL
    if not detail and not drawing.is_section(view):
        return False
    if not drawing.has_geometry(view):
        return False
    section = drawing._get(view, "BaseView", None) if detail else view
    if not drawing.alive(section):
        return False
    more = ""
    changed = False
    if detail:
        from . import drawing_threads

        changed = _switch_off(view)
        more = [tuple(view.AnchorPoint), drawing._value(view.Radius), _EXTRA.get(_key(section))]
        more += [drawing_threads.shown(section), tuple(section.Direction)]
        more += [drawing._get(section, "Fission180ThreadKey", "")]
    if not detail:
        more = _EXTRA.get(_key(view), [])
        if uncut_names(view) and _key(view) not in _EXTRA:
            return False  # (drawing_depth has not looked yet: what is there stays)
    made_from = _made_from(section, view, more)
    known = _KNOWN.get(_key(view))
    if known is not None and known[0] == made_from:
        lines = known[1]
    else:
        lines = lines_for(view)
        if lines is None:
            return False
        if len(_KNOWN) >= 100 and _key(view) not in _KNOWN:  # (each keeps its parts' shapes)
            _KNOWN.pop(next(iter(_KNOWN)))
        _KNOWN[_key(view)] = (made_from, lines)
    text = json.dumps([[round(c, 4) for c in line] for line in lines])
    shown = drawing._get(view, KEY, "") or "[]"
    if not detail:
        display = "Hide" if (_own(view) or not hatched(view)) else "PatHatch"
        if drawing._get(view, HATCHED, None) is None and _own(view):
            drawing._add(view, "App::PropertyBool", HATCHED, hatched(view))
        if display == "Hide" and view.CutSurfaceDisplay != "Hide":
            view.CutSurfaceDisplay = "Hide"
            changed = True
        elif display != "Hide" and view.CutSurfaceDisplay == "Hide":
            drawing._hatch(view)
            changed = True
    if text == shown or _any_order(text) == _any_order(shown):
        return changed
    gone = depth.take_off(view, list(drawing._get(view, TAGS, []) or []))
    tags = [
        str(drawing.cosmetic_line(view, V(x1, y1, 0), V(x2, y2, 0), style, weight))
        for x1, y1, x2, y2, weight, style in lines
    ]
    drawing._add(view, "App::PropertyStringList", TAGS, tags)
    drawing._add(view, "App::PropertyString", KEY, text)
    depth.draw_again(view, gone)
    return True


def hatch_tags(view):
    """The tags of the hatch lines (not of a whole part's outline): nothing to click on."""
    try:
        lines = json.loads(drawing._get(view, KEY, "") or "[]")
    except ValueError:
        return set()
    tags = drawing_added.names_now(view, drawing._get(view, TAGS, []))
    return {t for t, line in zip(tags, lines) if abs(line[4] - core_weight()) < 1e-6}


def angle_of(line):
    return math.degrees(math.atan2(line[3] - line[1], line[2] - line[0])) % 180.0
