# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a machine shop would send a drawing back for, said in words (ai-papers, 2026-12-22; no Qt).

A dimension lay outside the frame, a hole note was written across "SECTION A-A", the parts list
covered the front view, and every answer said Done. A person sees that; an AI (and a person who
exports without looking) has to be told. Every thing on the sheet is asked for the lines and
texts it puts on paper, by the same code that writes the DXF, and these are compared:

  problems(page)          [{"items": [names], "text": sentence}]
  about(page, objects)    those the given objects have a part in
  clear(page, obj, spots, put)  a thing moved to the first spot where nothing is wrong
  missing_sizes(page)     overall sizes and round edges no dimension, note or table gives
"""

import math

from . import drawing
from . import drawing_core as core
from . import log

CHAR = 0.67  # x its height, how wide a letter is (a caption in the PDF: 36.7 mm for 11 of 5 mm)
TOUCH = 0.3  # mm two texts may come into each other's box (a box is a little larger than its text)
OUT = 0.5  # mm past the frame that count as past it


class Ink:
    """Takes what is written to a drawing_core.DxfWriter and keeps texts, lines and circles."""

    def __init__(self):
        self.texts, self.lines, self.circles = [], [], []

    def layer(self, name, *_rest):
        return name

    def text(self, x, y, height, value, layer="0", align="left", rotation=0.0):
        value = str(value or "").strip()
        if value:
            self.texts.append((value, text_box(x, y, height, value, align, rotation)))

    def line(self, x1, y1, x2, y2, layer="0"):
        self.lines.append(((x1, y1), (x2, y2)))

    def circle(self, cx, cy, r, layer="0"):
        self.circles.append((cx, cy, r))

    def arc(self, cx, cy, r, start_deg, end_deg, layer="0"):
        sweep = (end_deg - start_deg) % 360.0 or 360.0
        count = max(2, int(sweep / 15.0) + 1)
        spots = []
        for i in range(count + 1):
            a = math.radians(start_deg + sweep * i / count)
            spots.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.lines += list(zip(spots, spots[1:]))

    def polyline(self, points, layer="0", closed=False):
        points = list(points)
        self.lines += list(zip(points, points[1:]))
        if closed and len(points) > 2:
            self.lines.append((points[-1], points[0]))

    def solid(self, points, layer="0"):
        pass  # (arrow heads: they are at the ends of their lines)

    def points(self):
        out = [p for line in self.lines for p in line]
        out += [p for _text, box in self.texts for p in box]
        for x, y, r in self.circles:
            out += [(x - r, y - r), (x + r, y + r)]
        return out


# ------------------------------------------------------------------ plane geometry
def text_box(x, y, height, text, align="left", rotation=0.0):
    """The four corners round a text: (x, y) the start, middle or end of its foot."""
    wide = CHAR * height * len(text)
    start = {"center": -wide / 2.0, "middle": -wide / 2.0, "right": -wide}.get(align, 0.0)
    c, s = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))
    corners = ((start, 0.0), (start + wide, 0.0), (start + wide, height), (start, height))
    return [(x + u * c - v * s, y + u * s + v * c) for u, v in corners]


def rect_box(rect):
    x0, y0, x1, y1 = rect
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def depth(a, b):
    """How far two convex outlines go into each other (mm; 0 or less: they do not). A line is
    an outline of two points."""
    least = float("inf")
    for shape in (a, b):
        count = len(shape) if len(shape) > 2 else 1
        for i in range(count):
            p, q = shape[i], shape[(i + 1) % len(shape)]
            n = math.hypot(q[0] - p[0], q[1] - p[1])
            if n < 1e-9:
                continue
            ux, uy = (q[0] - p[0]) / n, (q[1] - p[1]) / n
            ways = [(-uy, ux)] if len(shape) > 2 else [(-uy, ux), (ux, uy)]
            for nx, ny in ways:
                along_a = [x * nx + y * ny for x, y in a]
                along_b = [x * nx + y * ny for x, y in b]
                least = min(
                    least, max(along_a) - min(along_b), max(along_b) - min(along_a)
                )
    return 0.0 if least == float("inf") else least


# ------------------------------------------------------------------ the things of a sheet
def _table(obj):
    from . import drawing_tools

    return drawing_tools._is_table(obj)


def _called(obj, ink, kind=None):
    """How a thing is called in a sentence: "the dimension 34 (Dimension004)"."""
    said = ink.texts[0][0] if ink.texts else obj.Label
    if kind == "view":
        return "the view %s (%s)" % (obj.Label, obj.Name)
    if obj.TypeId == drawing.DIMENSION:
        return "the dimension %s (%s)" % (said, obj.Name)
    if obj.TypeId == drawing.BALLOON:
        return "the balloon %s (%s)" % (said, obj.Name)
    if _table(obj):
        return "the %s (%s)" % (obj.Label.lower(), obj.Name)
    return "the note '%s' (%s)" % (said, obj.Name)


def _own_view(obj):
    if obj.TypeId == drawing.DIMENSION:
        return obj.References2D[0][0] if obj.References2D else None
    if obj.TypeId == drawing.BALLOON:
        return drawing._get(obj, "SourceView", None)
    from . import drawing_annot

    if drawing_annot.is_annotation(obj):
        return drawing_annot.annotation_view(obj, drawing_annot.annotation_data(obj))
    return None


def _things(page):
    """[{"obj", "ink", "view", "kind"}] of a sheet; kind: "note", "table" or "view"."""
    views = drawing.all_views(page)
    shown = [o for o in views + drawing.annotations(page) if drawing._get(o, "Visibility", True)]
    return [one for one in (_thing(o, "view" if o in views else None) for o in shown) if one]


def _thing(obj, kind=None):
    ink = Ink()
    try:
        if kind == "view":
            drawing.dxf_view_notes(ink, obj)
        else:
            drawing.dxf_object(ink, obj)
        return {
            "obj": obj,
            "name": obj.Name,
            "ink": ink,
            "view": obj if kind == "view" else _own_view(obj),
            "kind": kind or ("table" if _table(obj) else "note"),
            "says": _called(obj, ink, kind),
        }
    except Exception as exc:
        log("drawing check: %s: %s" % (obj.Label, exc))
        return None


def _rects(page, things):
    """[(name, words, rectangle)]: what covers paper: views, tables, the title block."""
    from . import drawing_tools

    out = []
    for one in things:
        if one["kind"] == "view":
            out.append((one["name"], one["says"], drawing.view_rect(one["obj"])))
        elif one["kind"] == "table":
            out.append((one["name"], one["says"], drawing_tools.table_rect(one["obj"])))
    if drawing._get(page, "Fission180TitleBlock", False):
        rect = core.title_block_rect(
            drawing.standard_of(page), drawing.sheet_of(page), drawing.layout_of(page)
        )
        out.append(("", "the title block", rect))
    return out


def _outside(frame, points):
    x0, y0, x1, y1 = frame
    return any(
        x < x0 - OUT or y < y0 - OUT or x > x1 + OUT or y > y1 + OUT for x, y in points
    )


def _stands_for(a, b):
    """A broken view stands where the view it breaks stands."""
    return any(
        drawing.same(drawing._get(p, "Fission180BrokenOf", None), q) for p, q in ((a, b), (b, a))
    )


def _pair(a, b):
    """What is wrong between two things, or None."""
    for text_a, box_a in a["ink"].texts:
        for text_b, box_b in b["ink"].texts:
            if depth(box_a, box_b) > TOUCH:
                return "%s and %s are written over each other" % (a["says"], b["says"])
    for p, q in ((a, b), (b, a)):
        if p["kind"] == "table":
            continue  # (its lines: the rectangles are compared)
        for text, box in q["ink"].texts:
            high = math.dist(box[1], box[2])
            if any(depth(line, box) > 0.05 * high for line in map(list, p["ink"].lines)):
                return "a line of %s runs through the text of %s" % (p["says"], q["says"])
    for x, y, r in a["ink"].circles:
        for x2, y2, r2 in b["ink"].circles:
            if a["kind"] == b["kind"] == "note" and math.hypot(x - x2, y - y2) < r + r2 - TOUCH:
                return "%s and %s lie on each other" % (a["says"], b["says"])
    return None


def problems(page, only=None, things=None):
    """[{"items": [object names], "text": sentence}]; `only`: names, just what they are in."""
    things = _things(page) if things is None else things
    rects = _rects(page, things)
    frame = core.frame_rect(drawing.standard_of(page), drawing.sheet_of(page))
    wanted = (lambda *names: True) if only is None else (lambda *names: bool(set(names) & only))
    found = []

    def add(text, *names):
        found.append({"items": [n for n in names if n], "text": text})

    for one in things:
        if not wanted(one["name"]):
            continue
        points = one["ink"].points()
        if one["kind"] != "note":
            points = points + rect_box(next(r for n, _w, r in rects if n == one["name"]))
        if _outside(frame, points):
            add("%s reaches outside the sheet's frame" % one["says"], one["name"])
    for i, a in enumerate(things):
        for b in things[i + 1 :]:
            if not wanted(a["name"], b["name"]):
                continue
            wrong = _pair(a, b)
            if wrong:
                add(wrong, a["name"], b["name"])
    for i, (name, words, rect) in enumerate(rects):
        for other, other_words, other_rect in rects[i + 1 :]:
            if not wanted(name, other) or depth(rect_box(rect), rect_box(other_rect)) <= TOUCH:
                continue
            doc = page.Document
            if name and other and _stands_for(doc.getObject(name), doc.getObject(other)):
                continue
            add("%s and %s overlap" % (other_words, words), name, other)
        for one in things:
            if one["kind"] == "table" or one["name"] == name or not wanted(name, one["name"]):
                continue
            if one["view"] is not None and one["view"].Name == name:
                continue  # (a note may stand on its own view)
            texts = one["ink"].texts
            if one["kind"] == "view" and _parent(one["view"]) == name:
                # (a section's letters stand at its parent; its caption does not)
                caption = str(drawing._get(one["view"], "Caption", "") or "").strip()
                texts = [t for t in texts if t[0] == caption]
            if any(depth(box, rect_box(rect)) > TOUCH for _text, box in texts):
                add("%s is written over %s" % (one["says"], words), name, one["name"])
    return found


def _parent(view):
    parent = drawing._get(view, "BaseView", None)
    return parent.Name if parent is not None else None


def about(page, objects):
    return problems(page, {o.Name for o in objects})


def note_rects(page):
    """The rectangles round every dimension's value, note, symbol and balloon of a sheet."""
    out = []
    for one in _things(page):
        points = one["ink"].points() if one["kind"] == "note" else []
        points = points or [p for _text, box in one["ink"].texts for p in box]
        if one["kind"] != "table" and points:
            xs, ys = [p[0] for p in points], [p[1] for p in points]
            out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


def clear(page, obj, spots, put):
    """Move a thing to the first of `spots` where nothing is wrong with it (the one with the
    least wrong when there is none); `put(spot)` moves it. The first spot is where it is."""
    others = [t for t in _things(page) if t["name"] != obj.Name]
    best = None
    now = None
    for spot in spots:
        if now is not None:
            put(spot)
        now = spot
        one = _thing(obj)
        wrong = len(problems(page, {obj.Name}, others + [one])) if one else 0
        if best is None or wrong < best[0]:
            best = (wrong, spot)
        if not wrong:
            break
    if best is not None and best[1] is not now:
        put(best[1])
    return best[1] if best else None


def words(found, limit=6):
    """The problems as one sentence for an answer ("" when there are none)."""
    if not found:
        return ""
    said = [p["text"] for p in found[:limit]]
    more = len(found) - len(said)
    if more:
        said.append("and %d more" % more)
    return "; ".join(said)


# ------------------------------------------------------------------ sizes nobody gave
def _numbers(text):
    """The numbers a text says ("4x \u23006.60 THRU" -> 4, 6.6)."""
    import re

    # (words on a sheet, most of them the program's own, no box: 6,605 there is 6.605)
    said = text.replace(",", ".")
    return [float(n) for n in re.findall(r"\d+(?:\.\d+)?", said)]


def _given(page):
    """Every size (mm) the sheet gives: dimensions as measured, notes and tables as read."""
    from . import drawing_annot

    unit = 25.4 if drawing.units_of(page) == "in" else 1.0
    out = []
    for obj in drawing.annotations(page):
        if not drawing._get(obj, "Visibility", True):
            continue
        if obj.TypeId == drawing.DIMENSION:
            value = drawing.dimension_value(obj)
            if value is not None and not obj.Type.startswith("Angle"):
                out.append((obj.Type, abs(value)))
        elif drawing.kind(obj) == "HoleTable":
            for row in drawing.table_rows(obj):
                out += [("text", n * unit) for n in _numbers(str(row.get("Size", "")))]
        elif drawing_annot.is_annotation(obj):
            data = drawing_annot.annotation_data(obj)
            if data.get("kind") == "ordinate":
                out.append(("DistanceX", abs(drawing_annot.ordinate_value(obj) or 0.0)))
            elif data.get("kind") in ("holenote", "leader"):
                out += [("text", n * unit) for n in _numbers(drawing_annot.describe(obj))]
        elif obj.TypeId == drawing.ANNOTATION:
            out += [("text", n * unit) for n in _numbers(" ".join(obj.Text))]
    return out


def missing_sizes(pages):
    """["80 mm along X", "\u230012"]: the overall sizes and round edges of the one part the
    sheets draw that nothing on them gives. [] for an assembly (its parts have drawings)."""
    pages = list(pages)
    views = [v for page in pages for v in drawing.all_views(page)]
    bodies = {b.Name: b for v in views for b in drawing._view_sources(v) if drawing.alive(b)}
    if len(bodies) != 1:
        return []
    body = next(iter(bodies.values()))
    given = [g for page in pages for g in _given(page)]
    flat = [value for _type, value in given]

    def said(size, doubled=True):
        near = 0.006 + 1e-4 * size  # (a note is rounded to 0.01)
        return any(abs(v - size) < near or (doubled and abs(2 * v - size) < near) for v in flat)

    units = drawing.units_of(pages[0])
    out = []
    box = body.Shape.optimalBoundingBox(False)
    for axis, size in (("X", box.XLength), ("Y", box.YLength), ("Z", box.ZLength)):
        if not said(size, doubled=False):
            out.append("%s along %s" % (core.format_value(size, units), axis))
    round_ones = set()
    for face in body.Shape.Faces:
        surface = face.Surface
        if surface.TypeId == "Part::GeomCylinder":
            round_ones.add((round(2 * surface.Radius, 4), _whole(face)))
    wholes = {d for d, whole in round_ones if whole}
    for size, whole in sorted(round_ones):
        if (whole or size not in wholes) and not said(size):
            sign = core.DIAMETER_SIGN if whole else "R"
            out.append(sign + core.format_value(size if whole else size / 2.0, units))
    return out


def _whole(face):
    u0, u1, _v0, _v1 = face.ParameterRange
    return abs(u1 - u0) > math.pi + 1e-3  # (a hole cut in two halves counts as an arc's R)
