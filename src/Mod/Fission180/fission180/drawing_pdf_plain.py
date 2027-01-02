# SPDX-License-Identifier: LGPL-2.1-or-later
"""A drawing's PDF without the window (an AI working headless, a script).

TechDraw prints a sheet only from its window. A workshop asked by an AI for a drawing therefore
got a DXF, which many cannot print. Here the same lines, circles and texts that make the DXF
(drawing.write_sheet) are put in a PDF by hand: a page of the sheet's own size, the line widths
and dashes of the window's sheet, texts in osifont (embedded, so that they look as in the window
and can be searched; letters it lacks as outlines: sheet_letters.py), filled arrow heads, the logo, and the window PDF's layers.

    export(pages, path)     every sheet a page; metadata and links as the window's PDF has them
    notes(pages)            what it cannot show and the window's PDF does

SheetInk and build are plain Python (unit tests: test_drawing_pdf_plain.py).
"""

import base64
import math
import struct
import zlib

from . import drawing_pdf_core as pc
from . import drawing_pdf_objects as po
from .drawing_core import FONT_SIZE, foreign
from .drawing_pdf_objects import Name

# no-tr: begin (the content of a PDF, and what the AI tools read)
MM = pc.MM
# DXF layer -> (the PDF's layer, line width in mm, dashes in mm). The widths are x the drawing's
# visible line width where they follow it (Document Settings; thin lines are half: ISO 128).
VISIBLE = 0.5
STYLES = {
    "SHEET": ("border", 0.35, ()),
    "VISIBLE": ("visible", None, ()),
    "HIDDEN": ("hidden", 0.5, (3.0, 1.5)),
    "CENTER": ("centre", 0.18, (6.0, 1.5, 0.8, 1.5)),
    "HATCH": ("hatching", 0.13, ()),
    "THREAD": ("visible", 0.18, ()),
    "DIMENSIONS": ("annotations", 0.25, ()),
    "SYMBOLS": ("annotations", 0.25, ()),
    "TEXT": ("annotations", 0.25, ()),
    "TABLE": ("border", 0.25, ()),
}
OTHER = ("annotations", 0.25, ())
CIRCLE = 0.5522847498  # how far a quarter circle's handles reach, x its radius


class SheetInk:
    """Takes a sheet from drawing.write_sheet and gives a PDF page's content."""

    stacks = True  # (a dimension's two tolerances over one another: drawing._stacked)

    def __init__(self, size, font, line=VISIBLE, shape=None, drawn=None):
        """shape: sheet_letters.shape, for the texts osifont has no letters for; drawn: the
        drawing_pdf_font.DrawnLetters they go into."""
        self.size, self.font, self.visible = size, font, line
        self.shape, self.drawn = shape, drawn
        self.pen = None
        self.parts = {}  # PDF layer -> [bytes]
        self.images = []  # [(x, y, width, height, data address)] mm
        self.used = []

    # -- what write_sheet calls
    def layer(self, name, *_rest):
        return name

    def _open(self, name):
        layer, width, dashes = STYLES.get(name, OTHER)
        if name == "VISIBLE" or width is None:
            width = self.visible
        elif name == "HIDDEN":
            width = self.visible * 0.5
        if self.pen and name == "SHEET":
            width = self.pen
        dash = " ".join("%.2f" % (d * MM) for d in dashes)
        out = self.parts.setdefault(layer, [])
        out.append("%.3f w [%s] 0 d" % (width * MM, dash))
        return out

    def line(self, x1, y1, x2, y2, layer="0"):
        self._open(layer).append("%.3f %.3f m %.3f %.3f l S" % (x1 * MM, y1 * MM, x2 * MM, y2 * MM))

    def polyline(self, points, layer="0", closed=False):
        points = list(points)
        if len(points) < 2:
            return
        path = ["%.3f %.3f m" % (points[0][0] * MM, points[0][1] * MM)]
        path += ["%.3f %.3f l" % (x * MM, y * MM) for x, y in points[1:]]
        self._open(layer).append(" ".join(path) + (" s" if closed else " S"))

    def circle(self, cx, cy, r, layer="0"):
        self.arc(cx, cy, r, 0.0, 360.0, layer)

    def arc(self, cx, cy, r, start_deg, end_deg, layer="0"):
        sweep = (end_deg - start_deg) % 360.0 or 360.0
        count = max(1, int(math.ceil(sweep / 90.0 - 1e-9)))
        step = math.radians(sweep / count)
        reach = 4.0 / 3.0 * math.tan(step / 4.0) * r
        a = math.radians(start_deg)
        at = (cx + r * math.cos(a), cy + r * math.sin(a))
        path = ["%.3f %.3f m" % (at[0] * MM, at[1] * MM)]
        for _ in range(count):
            b = a + step
            p1 = (at[0] - reach * math.sin(a), at[1] + reach * math.cos(a))
            at = (cx + r * math.cos(b), cy + r * math.sin(b))
            p2 = (at[0] + reach * math.sin(b), at[1] - reach * math.cos(b))
            path.append("%.3f %.3f %.3f %.3f %.3f %.3f c" % tuple(c * MM for c in p1 + p2 + at))
            a = b
        self._open(layer).append(" ".join(path) + (" s" if sweep >= 360.0 else " S"))

    def solid(self, points, layer="0"):
        points = list(points)
        path = ["%.3f %.3f m" % (points[0][0] * MM, points[0][1] * MM)]
        path += ["%.3f %.3f l" % (x * MM, y * MM) for x, y in points[1:]]
        self._open(layer).append(" ".join(path) + " f")

    def text(self, x, y, height, value, layer="0", align="left", rotation=0.0):
        value = " ".join(str(value or "").split())  # (as the sheet's SVG shows it)
        if not value:
            return
        size = height * FONT_SIZE * MM
        said = not self.font.covers(value) or foreign(value)
        shape = self.shape(value) if said and self.shape is not None else None
        wide = (shape.width if shape else self.font.width(value)) / 1000.0 * size
        back = {"center": wide / 2.0, "middle": wide / 2.0, "right": wide}.get(align, 0.0)
        c, s = math.cos(math.radians(rotation)), math.sin(math.radians(rotation))
        out = self.parts.setdefault(STYLES.get(layer, OTHER)[0], [])
        place = (c, s, -s, c, x * MM - back * c, y * MM - back * s)
        if shape:  # (Chinese, Arabic...: the letters' outlines, each with what it says)
            where = "%.5f %.5f %.5f %.5f %.3f %.3f Tm" % place
            out.append("BT %s %s ET" % (where, self.drawn.show(shape.letters, size).decode("latin-1")))
            return
        if said:  # (a letter osifont lacks: search and copy still find the text)
            spoken = po.serialize(po.text_string(value)).decode("latin-1")
            out.append("/Span << /ActualText %s >> BDC" % spoken)
        out.append(
            "BT /F0 %.3f Tf %.5f %.5f %.5f %.5f %.3f %.3f Tm %s Tj ET"
            % ((size,) + place + (po.serialize(self.font.encode(value)).decode("latin-1"),))
        )
        if said:
            out.append("EMC")

    def image(self, x, y, width, height, data):
        self.images.append((x, y, width, height, data))

    # -- the page
    def content(self):
        """The page's content: the layers one after another, black on the bare page."""
        out = ["0 0 0 RG 0 0 0 rg 1 J 1 j"]
        order = [key for key, _name in pc.LAYERS]
        self.used = [k for k in order if self.parts.get(k)]
        if self.images and "border" not in self.used:
            self.used.append("border")
        for key in self.used:
            out.append("/OC /SF%s BDC" % key)
            if key == "border":
                for i, (x, y, w, h, _data) in enumerate(self.images):
                    out.append(
                        "q %.3f 0 0 %.3f %.3f %.3f cm /Im%d Do Q"
                        % (w * MM, h * MM, x * MM, y * MM, i)
                    )
            out += self.parts.get(key, [])
            out.append("EMC")
        return "\n".join(out).encode("latin-1")


# ------------------------------------------------------------------ pictures
def _png(raw):
    """(width, height, colours, samples, alpha or None) of an 8 bit PNG, or None for another
    kind (interlaced, 16 bit)."""
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    pos, packed, palette, clear = 8, b"", b"", b""
    width = height = depth = kind = laced = 0
    while pos + 8 <= len(raw):
        size, name = struct.unpack(">I4s", raw[pos : pos + 8])
        body = raw[pos + 8 : pos + 8 + size]
        pos += size + 12
        if name == b"IHDR":
            width, height, depth, kind, _c, _f, laced = struct.unpack(">IIBBBBB", body)
        elif name == b"PLTE":
            palette = body
        elif name == b"tRNS":
            clear = body
        elif name == b"IDAT":
            packed += body
    count = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(kind)
    if depth != 8 or laced or not count:
        return None
    data, row = zlib.decompress(packed), width * count
    before, lines = bytearray(row), []
    for y in range(height):
        start = y * (row + 1)
        way, line = data[start], bytearray(data[start + 1 : start + 1 + row])
        for i in range(row if way else 0):
            left = line[i - count] if i >= count else 0
            up = before[i]
            if way == 1:
                add = left
            elif way == 2:
                add = up
            elif way == 3:
                add = (left + up) // 2
            else:
                corner = before[i - count] if i >= count else 0
                guess = left + up - corner
                far = abs(guess - left), abs(guess - up), abs(guess - corner)
                add = left if far[0] <= far[1] and far[0] <= far[2] else up
                add = corner if far[2] < min(far[0], far[1]) else add
            line[i] = (line[i] + add) & 255
        lines.append(bytes(line))
        before = line
    whole = b"".join(lines)
    if kind == 3:
        rgb = b"".join(palette[3 * i : 3 * i + 3] for i in whole)
        alpha = bytes(clear[i] if i < len(clear) else 255 for i in whole) if clear else None
        return width, height, 3, rgb, alpha
    if kind in (4, 6):
        colours = count - 1
        alpha = whole[colours::count]
        rgb = bytearray(width * height * colours)
        for k in range(colours):
            rgb[k::colours] = whole[k::count]
        return width, height, colours, bytes(rgb), alpha
    return width, height, count, whole, None


def _jpeg_size(raw):
    """(width, height, colours) of a JPEG, or None."""
    pos = 2
    while pos + 9 < len(raw) and raw[pos] == 0xFF:
        mark, size = raw[pos + 1], struct.unpack(">H", raw[pos + 2 : pos + 4])[0]
        if 0xC0 <= mark <= 0xCF and mark not in (0xC4, 0xC8, 0xCC):
            high, wide, count = struct.unpack(">HHB", raw[pos + 5 : pos + 10])
            return wide, high, count
        pos += 2 + size
    return None


def _picture(doc, address):
    """The image object of a logo (a data address of a PNG or JPEG), or None."""
    raw = base64.b64decode(str(address).partition(",")[2] or str(address))
    head = {b"Type": Name(b"XObject"), b"Subtype": Name(b"Image"), b"BitsPerComponent": 8}
    spaces = {1: Name(b"DeviceGray"), 3: Name(b"DeviceRGB")}
    if raw[:2] == b"\xff\xd8":
        size = _jpeg_size(raw)
        if size is None or size[2] not in spaces:
            return None
        head.update({b"Width": size[0], b"Height": size[1], b"ColorSpace": spaces[size[2]]})
        return doc.add(dict(head, **{}) | {b"Filter": Name(b"DCTDecode")}, raw)
    found = _png(raw)
    if found is None:
        return None
    width, height, colours, samples, alpha = found
    head.update({b"Width": width, b"Height": height, b"Filter": Name(b"FlateDecode")})
    if alpha is not None:
        mask = dict(head)
        mask[b"ColorSpace"] = spaces[1]
        head[b"SMask"] = doc.add(mask, zlib.compress(alpha))
    head[b"ColorSpace"] = spaces[colours]
    return doc.add(head, zlib.compress(samples))


# ------------------------------------------------------------------ the file
def build(inks, font, drawn=None):
    """The PDF (bytes) of sheets drawn on SheetInk, in order; drawn: their DrawnLetters."""
    doc = po.Document({}, {}, {}, b"1.5")
    contents = [ink.content() for ink in inks]  # (which also says what letters are used)
    fonts = {b"F0": font.objects(doc)}
    if drawn is not None:
        fonts.update(drawn.objects(doc))
    layers = {}
    for key, name in pc.LAYERS:
        if any(key in ink.used for ink in inks):
            layers[key] = doc.add({b"Type": Name(b"OCG"), b"Name": po.text_string(name)})
    tree = doc.add({})
    pages = []
    for ink, content in zip(inks, contents):
        pictures = {}
        for i, one in enumerate(ink.images):
            ref = _picture(doc, one[4])
            # (a kind of picture this cannot read is an empty form, so that the page is whole)
            pictures[b"Im%d" % i] = ref or doc.add(
                {
                    b"Type": Name(b"XObject"),
                    b"Subtype": Name(b"Form"),
                    b"BBox": [0, 0, 1, 1],
                },
                b" ",
            )
        resources = {
            b"Font": dict(fonts),
            b"Properties": {b"SF" + k.encode("ascii"): layers[k] for k in ink.used},
        }
        if pictures:
            resources[b"XObject"] = pictures
        pages.append(
            doc.add(
                {
                    b"Type": Name(b"Page"),
                    b"Parent": tree,
                    b"MediaBox": [0, 0] + [round(v * MM, 3) for v in ink.size],
                    b"Resources": resources,
                    b"Contents": doc.add(
                        {b"Filter": Name(b"FlateDecode")}, zlib.compress(content, 6)
                    ),
                }
            )
        )
    doc.objects[tree.num] = {b"Type": Name(b"Pages"), b"Kids": pages, b"Count": len(pages)}
    order = [layers[k] for k, _n in pc.LAYERS if k in layers]
    doc.trailer[b"Root"] = doc.add(
        {
            b"Type": Name(b"Catalog"),
            b"Pages": tree,
            b"OCProperties": {
                b"OCGs": order,
                b"D": {
                    b"Name": po.text_string("Fission 180 drawing layers"),
                    b"Order": order,
                    b"ON": list(order),
                    b"OFF": [],
                },
            },
        }
    )
    return doc.write(b"1.5")


def export(pages, path):
    """The sheets as one PDF at `path`, drawn without the window. Raises drawing.DrawingError."""
    from . import drawing, drawing_core, drawing_pdf_export, drawing_pdf_font, drawing_settings
    from . import export as files
    from . import log, sheet_letters

    if not pages:
        raise drawing.DrawingError("There is no sheet to export.")
    font, why = drawing_pdf_font.load(drawing_pdf_export.font_path())
    if why:
        log("PDF text font: %s (Helvetica is used instead)" % why)
    inks, drawn = [], drawing_pdf_font.DrawnLetters()
    for page in pages:
        size = drawing_core.sheet_size(drawing.standard_of(page), drawing.sheet_of(page))
        ink = SheetInk(size, font, drawing_settings.settings(page).get("line") or VISIBLE, sheet_letters.shape, drawn)
        drawing.write_sheet(ink, page)
        inks.append(ink)
    data = build(inks, font, drawn)
    meta = drawing_pdf_export.metadata(pages[0])
    meta["producer"] = meta["producer"].replace("TechDraw, Qt PDF", "TechDraw")
    data, _report = pc.enhance(data, [{"size": ink.size} for ink in inks], meta)
    with files.whole(path, drawing.DrawingError) as part:
        with open(part, "wb") as handle:
            handle.write(data)
    return path


def notes(pages):
    """What the window's PDF shows and this one does not, in words ("" for nothing)."""
    from . import drawing

    shaded = [
        v.Label
        for page in pages
        for v in drawing.all_views(page)
        if drawing._get(v, "Visibility", True) and "Shaded" in drawing.style_of(v)
    ]
    if not shaded:
        return ""
    return " Made without the window: %s shown by lines only, not shaded." % ", ".join(shaded)
# no-tr: end
