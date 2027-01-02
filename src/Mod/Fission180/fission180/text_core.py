# SPDX-License-Identifier: LGPL-2.1-or-later
"""Where the letters of a sketch text go, Fusion's way. Pure Python (no FreeCAD, no Qt):
positions and transforms only; text.py turns them into glyph outlines.

Fusion's Text dialog (Autodesk help "Reference: Text dialog", "Create text in a sketch"):
  Type          Text (inside a rectangular frame placed with two clicks) or Text On Path
  Text          one or more lines. Since Fusion's September 2025 release the box is an
                expression: literal text in single quotes, joined with + to parameter
                names ('Rev ' + version). evaluate() reads that, and plain text without
                any quote as typed (Fusion shows it red and greys out OK).
  Height        the height of the font's em box (a capital is about 0.7 of it in Arial)
  Angle         the frame's rotation (Text)
  Font, Bold / Italic / Underline
  Alignment     Horizontal Left / Center / Right, Vertical Top / Middle / Bottom inside
                the frame; on a path: Left / Center / Right along the path
  Character Spacing  percent of the font's own spacing, 0 = the font's spacing
  Flip          Horizontal and / or Vertical
  Placement     Above / Below the path, Fit to Path (Text On Path)

Coordinates: the frame's own axes have their origin at the frame's bottom left corner
(before the Angle turns it), x to the right, y up; sketch millimetres.
An affine transform is a tuple (a, b, c, d, e, f): x' = a x + b y + e, y' = c x + d y + f.
"""

import math
import re
from . import typed_number
from .i18n import tr, trn

TYPE_TEXT = "text"
TYPE_PATH = "path"
TYPES = (TYPE_TEXT, TYPE_PATH)
H_ALIGNS = ("left", "center", "right")
V_ALIGNS = ("top", "middle", "bottom")
MIN_HEIGHT = 0.01  # mm
MAX_HEIGHT = 100000.0
MIN_SPACING = -50.0  # percent: below this letters run into each other
MAX_SPACING = 1000.0
MAX_CHARS = 2000  # a pasted page of text would take minutes to outline
BOLD_EXTRA = 1.0 / 24.0  # FreeType's embolden: the outline grows by em/48 on each side
ITALIC_SLANT = 0.2126  # tan(12 degrees), FreeType's oblique slant
SNAP_NAMES = (
    "bottom_left",
    "bottom",
    "bottom_right",
    "right",
    "top_right",
    "top",
    "top_left",
    "left",
    "center",
)


class TextError(ValueError):
    """The text cannot be made as asked; the message says why and what to do."""


# -- the Text box --------------------------------------------------------------------------
def _tokens(expr):
    """[("str", text) | ("name", name) | ("num", text) | ("plus", "+")] or TextError."""
    tokens = []
    i, n = 0, len(expr)
    while i < n:
        ch = expr[i]
        if ch in " \t\r\n":
            i += 1
        elif ch == "+":
            tokens.append(("plus", "+"))
            i += 1
        elif ch in "'‘’":
            i += 1
            out = []
            while True:
                if i >= n:
                    raise TextError(tr("A quote is not closed: end the text with ' (a single quote)."))
                c = expr[i]
                if c == "\\" and i + 1 < n:
                    out.append(expr[i + 1])
                    i += 2
                    continue
                if c in "'‘’":
                    i += 1
                    break
                out.append(c)
                i += 1
            tokens.append(("str", "".join(out)))
        elif ch.isalpha() or ch == "_":
            j = i
            while j < n and (expr[j].isalnum() or expr[j] in "_."):
                j += 1
            tokens.append(("name", expr[i:j]))
            i = j
        elif ch.isdigit() or (ch in ".,-" and i + 1 < n and expr[i + 1].isdigit()):
            j = typed_number.NUMBER.match(expr, i + (ch == "-")).end()
            tokens.append(("num", expr[i:j]))
            i = j
        else:
            raise TextError(tr("'{letter}' cannot be read here.", letter=ch))
    return tokens


def _plain(text):
    try:
        return typed_number.plain(text)
    except ValueError as exc:
        raise TextError(str(exc))


def format_value(value):
    """A parameter's value as it appears in text: 12, 2.5 (no unit, no trailing zeros)."""
    if isinstance(value, str):
        return value
    try:
        number = float(getattr(value, "Value", value))
    except (TypeError, ValueError):
        return str(value)
    if abs(number - round(number)) < 1e-9:
        return str(int(round(number)))
    return ("%.6f" % number).rstrip("0").rstrip(".")


def is_expression(expr):
    """True when the Text box holds Fusion's expression form (it has a quote)."""
    return any(q in (expr or "") for q in "'‘’")


def evaluate(expr, lookup=None):
    """The text a Text box `expr` stands for. lookup(name) gives a parameter's value (or
    raises KeyError). Without any quote the box is taken as typed, except when it is
    exactly a parameter's name."""
    expr = expr if expr is not None else ""
    if not is_expression(expr):
        name = expr.strip()
        if lookup is not None and name and name.replace("_", "a").replace(".", "a").isalnum():
            try:
                return format_value(lookup(name))
            except KeyError:
                pass
        return expr
    expr = _choices(expr, lookup)
    tokens = _tokens(expr)
    if not tokens:
        return ""
    parts = []
    want_term = True
    for kind, text in tokens:
        if want_term:
            if kind == "str":
                parts.append(text)
            elif kind == "num":
                parts.append(format_value(_plain(text)))
            elif kind == "name":
                if lookup is None:
                    raise TextError(tr("'{name}' is not a parameter.", name=text))
                try:
                    parts.append(format_value(lookup(text)))
                except KeyError:
                    raise TextError(
                        tr("'{name}' is not a parameter. Put text in single quotes: '{name}'.", name=text)
                    )
            else:
                raise TextError(tr("A + needs text or a parameter on both sides."))
            want_term = False
        else:
            if kind != "plus":
                raise TextError(tr("Join text and parameters with +, e.g. 'Rev ' + version."))
            want_term = True
    if want_term:
        raise TextError(tr("A + needs text or a parameter on both sides."))
    return "".join(parts)


_IF = re.compile(r"if\s*\(")
_EQUAL = re.compile(r"==|!=|<>|=")


def _choices(expr, lookup):
    """`expr` with each if(condition; text; text) outside quotes put as the text it gives, quoted
    (Autodesk's API help on text parameters: if (Length < 20 mm; 'Short'; 'Long')). A condition
    on numbers is lookup.test's (parameters_text), one with a quote compares two texts."""
    i = 0
    while i < len(expr):
        if expr[i] in QUOTES:
            i = _after_quote(expr, i)
            continue
        found = _IF.match(expr, i)
        if found is None:
            word = re.compile(r"\w+").match(expr, i)
            i = word.end() if word else i + 1
            continue
        parts, end = _arguments(expr, found.end())
        if len(parts) != 3:
            raise TextError(tr("if is written like this: if(Width > 30 mm; 'wide'; 'narrow')."))
        chosen = parts[1] if _holds(parts[0], lookup) else parts[2]
        said = literal(evaluate(chosen.strip(), lookup))
        expr = expr[:i] + said + expr[end:]
        i += len(said)
    return expr


def _after_quote(expr, i):
    i += 1
    while i < len(expr) and expr[i] not in QUOTES:
        i += 2 if expr[i] == "\\" else 1
    return i + 1


def _arguments(expr, i):
    """([the pieces between ; from `i`], the place after the closing bracket)."""
    parts, depth, start = [], 0, i
    while i < len(expr):
        ch = expr[i]
        if ch in QUOTES:
            i = _after_quote(expr, i)
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            if depth == 0:
                return parts + [expr[start:i]], i + 1
            depth -= 1
        elif ch == ";" and depth == 0:
            parts.append(expr[start:i])
            start = i + 1
        i += 1
    raise TextError(tr("A bracket is not closed: if(Width > 30 mm; 'wide'; 'narrow')."))


def _holds(condition, lookup):
    if is_expression(condition):
        i = 0
        while i < len(condition):
            if condition[i] in QUOTES:
                i = _after_quote(condition, i)
                continue
            sign = _EQUAL.match(condition, i)
            if sign:
                same = evaluate(condition[:i].strip(), lookup) == evaluate(
                    condition[sign.end() :].strip(), lookup
                )
                return same if sign.group() in ("=", "==") else not same
            i += 1
        raise TextError(tr("A condition compares two things, for example Material == 'Steel'."))
    test = getattr(lookup, "test", None)
    if test is None:
        raise TextError(tr("The condition '{condition}' cannot be worked out here.", condition=condition.strip()))
    return test(condition.strip())


def _name_spans(expr):
    """[(start, end)] of the names outside quotes in the Text box form `expr`."""
    found, i = [], 0
    while i < len(expr):
        ch = expr[i]
        if ch in QUOTES:
            i += 1
            while i < len(expr) and expr[i] not in QUOTES:
                i += 2 if expr[i] == "\\" else 1
            i += 1
        elif ch.isalpha() or ch == "_":
            j = i
            while j < len(expr) and (expr[j].isalnum() or expr[j] in "_."):
                j += 1
            if not expr[j:].lstrip().startswith("("):  # (if and the functions are no names)
                found.append((i, j))
            i = j
        else:
            i += 1
    return found


QUOTES = "'\u2018\u2019"


def names_in(expr, known=None):
    """The parameter names a Text box uses. Without a quote it is one only when the whole box is a
    name (in `known`, when given: LUCA is a text until there is a parameter LUCA)."""
    expr = expr or ""
    if is_expression(expr):
        return {expr[a:b].split("Parameters.", 1)[-1] for a, b in _name_spans(expr)}
    name = expr.strip().split("Parameters.", 1)[-1]
    return {name} if name and known is not None and name in known else set()


def rename(expr, old, new):
    """`expr` with the parameter `old` called `new`; what is in quotes stays."""
    expr = expr or ""
    if not is_expression(expr):
        return new if expr.strip() == old else expr
    for a, b in reversed(_name_spans(expr)):
        word = expr[a:b]
        if word.split("Parameters.", 1)[-1] == old:
            expr = expr[:a] + word[: len(word) - len(old)] + new + expr[b:]
    return expr


def literal(text):
    """The Text box form of plain text (quoted, quotes escaped): Fusion's own spelling."""
    return "'" + (text or "").replace("\\", "\\\\").replace("'", "\\'") + "'"


def check_text(text):
    """Raise TextError unless the text has something to draw."""
    if text is None or not text.strip():
        raise TextError(tr("Type some text first: an empty text makes no profile."))
    if len(text) > MAX_CHARS:
        raise TextError(
            trn(
                "That is too much text ({n} character, at most {most}).",
                "That is too much text ({n} characters, at most {most}).",
                len(text), most=MAX_CHARS,
            )
        )


def check_height(height):
    if height is None or not (MIN_HEIGHT <= float(height) <= MAX_HEIGHT):
        raise TextError(
            tr(
                "The height must be between {least} and {most} mm.",
                least="%g" % MIN_HEIGHT,
                most="%g" % MAX_HEIGHT,
            )
        )


def check_spacing(spacing):
    if not (MIN_SPACING <= float(spacing) <= MAX_SPACING):
        raise TextError(
            tr(
                "Character Spacing must be between {least} % and {most} %.",
                least="%g" % MIN_SPACING,
                most="%g" % MAX_SPACING,
            )
        )


# -- affine transforms ---------------------------------------------------------------------------
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def compose(outer, inner):
    """outer after inner."""
    a1, b1, c1, d1, e1, f1 = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        a1 * e2 + b1 * f2 + e1,
        c1 * e2 + d1 * f2 + f1,
    )


def chain(*transforms):
    """The transforms applied left to right (the first one first)."""
    result = IDENTITY
    for t in transforms:
        result = compose(t, result)
    return result


def apply(t, x, y):
    a, b, c, d, e, f = t
    return (a * x + b * y + e, c * x + d * y + f)


def translation(dx, dy):
    return (1.0, 0.0, 0.0, 1.0, float(dx), float(dy))


def rotation(radians, about=(0.0, 0.0)):
    co, si = math.cos(radians), math.sin(radians)
    px, py = about
    return (co, -si, si, co, px - co * px + si * py, py - si * px - co * py)


def scaling(sx, sy=None, about=(0.0, 0.0)):
    sy = sx if sy is None else sy
    px, py = about
    return (float(sx), 0.0, 0.0, float(sy), px - sx * px, py - sy * py)


def shear_x(k):
    """x' = x + k y (a slant: italic)."""
    return (1.0, float(k), 0.0, 1.0, 0.0, 0.0)


def determinant(t):
    return t[0] * t[3] - t[1] * t[2]


def inverse(t):
    a, b, c, d, e, f = t
    det = a * d - b * c
    if abs(det) < 1e-15:
        raise TextError("A text transform collapsed to nothing.")  # no-tr
    ia, ib, ic, id_ = d / det, -b / det, -c / det, a / det
    return (ia, ib, ic, id_, -(ia * e + ib * f), -(ic * e + id_ * f))


# -- lines of text ----------------------------------------------------------------------------
class Glyph:
    """One character placed: `x`, `y` its pen origin on the baseline (layout mm, before
    flips / frame), `advance` its advance (mm), `line` its line number."""

    __slots__ = ("char", "x", "y", "advance", "line")

    def __init__(self, char, x, y, advance, line):
        self.char = char
        self.x = x
        self.y = y
        self.advance = advance
        self.line = line

    def __repr__(self):
        return "Glyph(%r, %.4f, %.4f)" % (self.char, self.x, self.y)


def line_pens(text, font, spacing=0.0, bold_extra=0.0):
    """([(char, pen x)], advance width) of one line in font units. Character Spacing
    widens each character's advance by `spacing` percent of itself (Fusion: a percent of
    the font's own spacing, 0 keeps it). Pair kerning as FreeType applies it."""
    pens = []
    pen = 0.0
    previous = None
    factor = 1.0 + float(spacing) / 100.0
    last_extra = 0.0
    for char in text:
        if previous is not None:
            pen += font.kerning(previous, char)
        pens.append((char, pen))
        advance = font.advance(char) + bold_extra
        step = advance * factor
        last_extra = step - advance
        pen += step
        previous = char
    width = pen - last_extra if pens else 0.0  # no spacing after the last letter
    return pens, max(0.0, width)


def lines_of(text):
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")


WRAP_TOL = 1e-6  # mm: a line exactly as wide as its frame (a frame sized to it) stays whole


def wrapped_rows(text, font, height, width, spacing=0.0, bold_extra=0.0):
    """The text's lines with the words that run past `width` (mm) put on the next line,
    as in a text box: a line breaks at the last space that fits (the space itself is
    dropped); a word wider than the whole frame is broken between letters. Lines typed
    with Enter stay lines; a width of 0 wraps nothing (Text On Path, a frameless text)."""
    rows = lines_of(text)
    if width <= WRAP_TOL:
        return rows
    limit = width / em_scale(font, height) + WRAP_TOL / em_scale(font, height)

    def fits(candidate):
        return line_pens(candidate, font, spacing, bold_extra)[1] <= limit

    out = []
    for row in rows:
        if fits(row):
            out.append(row)
            continue
        start = len(out)
        line = ""
        for word in _words(row):
            if line and not fits((line + word).rstrip(" ")):
                out.append(line.rstrip(" "))
                line = word.lstrip(" ")
            else:
                line += word
            line = _break_word(line, fits, out)
        if line.strip(" ") or len(out) == start:
            out.append(line.rstrip(" "))
    return out


def _break_word(line, fits, out):
    """A line still wider than the frame (one word longer than the frame is wide): as
    many letters as fit go on lines of their own (at least one, so it ends); the rest is
    returned."""
    while line and not fits(line.rstrip(" ")):
        cut = 1
        while cut < len(line) and fits(line[: cut + 1]):
            cut += 1
        out.append(line[:cut])
        line = line[cut:]
    return line


def _words(row):
    """`row` cut before each word: ["hello", " world", "  again"] (the spaces stay with
    the word after them, so a line put back together is the row)."""
    words, current, in_space = [], "", False
    for char in row:
        if char == " ":
            if current and not in_space:
                words.append(current)
                current = ""
            in_space = True
        else:
            in_space = False
        current += char
    if current:
        words.append(current)
    return words


def em_scale(font, height):
    return float(height) / float(font.units_per_em or 1000)


def block(
    text,
    font,
    height,
    spacing=0.0,
    h_align="left",
    v_align="bottom",
    width=0.0,
    frame_height=0.0,
    bold=False,
    wrap=False,
):
    """Glyphs of a multi-line text set inside a frame of `width` x `frame_height` (mm,
    frame axes). Lines are spaced by the font's line height; each line is aligned
    left / centre / right inside the width; the block top / middle / bottom inside the
    frame height (the font's ascender to descender). With `wrap` the words that run past
    the width go on the next line (wrapped_rows). Returns (glyphs, lines) where
    lines = [(x0, x1, baseline y)] per line (for the underline)."""
    if h_align not in H_ALIGNS:
        raise TextError("Unknown horizontal alignment %r." % h_align)  # no-tr
    if v_align not in V_ALIGNS:
        raise TextError("Unknown vertical alignment %r." % v_align)  # no-tr
    scale = em_scale(font, height)
    extra = BOLD_EXTRA * font.units_per_em if bold else 0.0
    if wrap:
        rows = wrapped_rows(text, font, height, width, spacing, extra)
    else:
        rows = lines_of(text)
    ascent = font.ascender * scale
    descent = -font.descender * scale  # positive
    step = max(font.line_height * scale, 1e-9)
    count = len(rows)
    block_height = ascent + descent + (count - 1) * step
    if v_align == "top":
        top = frame_height
    elif v_align == "bottom":
        top = block_height
    else:
        top = (frame_height + block_height) / 2.0
    glyphs, lines = [], []
    for number, row in enumerate(rows):
        pens, advance = line_pens(row, font, spacing, extra)
        line_width = advance * scale
        if h_align == "left":
            x0 = 0.0
        elif h_align == "center":
            x0 = (width - line_width) / 2.0
        else:
            x0 = width - line_width
        baseline = top - ascent - number * step
        for char, pen in pens:
            glyphs.append(
                Glyph(char, x0 + pen * scale, baseline, font.advance(char) * scale, number)
            )
        lines.append((x0, x0 + line_width, baseline))
    return glyphs, lines


def text_extent(text, font, height, spacing=0.0, bold=False, wrap_width=0.0):
    """(width, height) mm of the text's lines (the frame a text needs); with `wrap_width`
    the lines as wrapped at that width."""
    scale = em_scale(font, height)
    extra = BOLD_EXTRA * font.units_per_em if bold else 0.0
    if wrap_width > 0.0:
        rows = wrapped_rows(text, font, height, wrap_width, spacing, extra)
    else:
        rows = lines_of(text)
    width = max((line_pens(r, font, spacing, extra)[1] for r in rows), default=0.0) * scale
    ascent = font.ascender * scale
    descent = -font.descender * scale
    step = font.line_height * scale
    return width, ascent + descent + (len(rows) - 1) * step


def underline_box(font, height, x0, x1, baseline):
    """(x0, y_bottom, x1, y_top) of a line's underline (the font's 'post' position)."""
    scale = em_scale(font, height)
    top = baseline + font.underline_position * scale
    bottom = top - max(font.underline_thickness, 1) * scale
    return (x0, bottom, x1, top)


# -- the frame -----------------------------------------------------------------------------------
MIN_FRAME = 1e-6


def frame_from_points(p1, p2):
    """(corner, width, height) of the upright frame between two clicked corners."""
    x0, x1 = sorted((float(p1[0]), float(p2[0])))
    y0, y1 = sorted((float(p1[1]), float(p2[1])))
    return (x0, y0), x1 - x0, y1 - y0


def frame_transform(corner, angle_deg, width, frame_height, flip_h=False, flip_v=False):
    """Frame axes -> sketch: the flips mirror the text about the frame's middle lines,
    then the frame turns by the Angle about its corner and sits at the corner."""
    t = IDENTITY
    if flip_h:
        t = compose((-1.0, 0.0, 0.0, 1.0, float(width), 0.0), t)
    if flip_v:
        t = compose((1.0, 0.0, 0.0, -1.0, 0.0, float(frame_height)), t)
    t = compose(rotation(math.radians(angle_deg)), t)
    return compose(translation(*corner), t)


def frame_corners(corner, angle_deg, width, frame_height):
    """[bottom left, bottom right, top right, top left] in sketch coordinates."""
    t = frame_transform(corner, angle_deg, width, frame_height)
    return [
        apply(t, x, y) for x, y in ((0, 0), (width, 0), (width, frame_height), (0, frame_height))
    ]


def frame_from_corners(bottom_left, bottom_right, top_right, top_left):
    """(corner, angle degrees, width, height) of a frame given its four corners."""
    bx, by = bottom_left
    dx, dy = bottom_right[0] - bx, bottom_right[1] - by
    width = math.hypot(dx, dy)
    angle = math.degrees(math.atan2(dy, dx)) if width > MIN_FRAME else 0.0
    ux, uy = top_left[0] - bx, top_left[1] - by
    # the height along the frame's own up direction (a frame dragged out of square
    # by hand still gives a sensible box)
    up = (-math.sin(math.radians(angle)), math.cos(math.radians(angle)))
    height = ux * up[0] + uy * up[1]
    return (bx, by), angle, width, height


def resized_frame(corner, angle_deg, width, frame_height, which, point, minimum=0.5):
    """The frame after its corner `which` (0 bottom left, 1 bottom right, 2 top right, 3 top
    left) was dragged to `point`: the opposite corner stays, the angle stays, the size
    follows the pointer along the frame's own axes (never below `minimum`; the frame does
    not turn inside out). Returns (bottom-left corner, angle degrees, width, height)."""
    corners = frame_corners(corner, angle_deg, width, frame_height)
    opposite = corners[(which + 2) % 4]
    a = math.radians(angle_deg)
    ex, ey = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    dx, dy = point[0] - opposite[0], point[1] - opposite[1]
    sign_x = 1.0 if which in (1, 2) else -1.0
    sign_y = 1.0 if which in (2, 3) else -1.0
    w = max(minimum, sign_x * (dx * ex[0] + dy * ex[1]))
    h = max(minimum, sign_y * (dx * ey[0] + dy * ey[1]))
    back_x = w if which in (0, 3) else 0.0  # from the opposite corner to the bottom left
    back_y = h if which in (0, 1) else 0.0
    bl = (
        opposite[0] - ex[0] * back_x - ey[0] * back_y,
        opposite[1] - ex[1] * back_x - ey[1] * back_y,
    )
    return bl, angle_deg, w, h


def snap_points(corner, angle_deg, width, frame_height):
    """{name: (x, y)} the frame's corners, edge middles and centre (sketch coordinates):
    the points Fusion lets you click to turn the frame about."""
    t = frame_transform(corner, angle_deg, width, frame_height)
    w, h = width, frame_height
    local = {
        "bottom_left": (0.0, 0.0),
        "bottom": (w / 2.0, 0.0),
        "bottom_right": (w, 0.0),
        "right": (w, h / 2.0),
        "top_right": (w, h),
        "top": (w / 2.0, h),
        "top_left": (0.0, h),
        "left": (0.0, h / 2.0),
        "center": (w / 2.0, h / 2.0),
    }
    return {name: apply(t, *xy) for name, xy in local.items()}


def turned_corner(corner, angle_deg, width, frame_height, pivot, new_angle_deg):
    """The frame's corner after turning it to `new_angle_deg` about the snap point named
    `pivot` (or a point (x, y)), which stays where it is."""
    if isinstance(pivot, str):
        point = snap_points(corner, angle_deg, width, frame_height)[pivot]
    else:
        point = pivot
    delta = math.radians(new_angle_deg - angle_deg)
    return apply(rotation(delta, about=point), *corner)


def angle_about(pivot, start, now):
    """Degrees turned about `pivot` from point `start` to point `now` (a drag)."""
    a0 = math.atan2(start[1] - pivot[1], start[0] - pivot[0])
    a1 = math.atan2(now[1] - pivot[1], now[0] - pivot[0])
    turn = math.degrees(a1 - a0)
    while turn > 180.0:
        turn -= 360.0
    while turn <= -180.0:
        turn += 360.0
    return turn


def normal_angle(angle):
    """An angle in (-180, 180]."""
    angle = math.fmod(float(angle), 360.0)
    if angle > 180.0:
        angle -= 360.0
    elif angle <= -180.0:
        angle += 360.0
    return angle


# -- text on a path -------------------------------------------------------------------------------
def path_slots(glyphs, line_width, path_length, align="left", fit=False, closed=False):
    """Where each glyph's middle goes along a path (distance from the path's start, in
    reading direction). Fit to Path spreads the letters over the whole path (their
    size stays); otherwise they keep their spacing and sit at the path's start, middle
    or end. On a closed path (a circle) Fit leaves the same gap between the last letter
    and the first as between the others: the ends meet. Returns [(glyph, distance)]."""
    if not glyphs:
        return []
    mids = [g.x + g.advance / 2.0 for g in glyphs]
    if fit:
        if len(glyphs) == 1:
            return [(glyphs[0], path_length / 2.0)]
        first = glyphs[0].advance / 2.0
        last = glyphs[-1].advance / 2.0
        span = mids[-1] - mids[0]
        if closed:
            whole = span + first + last  # once round: the letters and the gap that closes
            k = path_length / whole if whole > 1e-12 else 0.0
            return [(g, (first + m - mids[0]) * k) for g, m in zip(glyphs, mids)]
        room = max(path_length - first - last, 0.0)
        k = room / span if span > 1e-12 else 0.0
        return [(g, first + (m - mids[0]) * k) for g, m in zip(glyphs, mids)]
    if align == "left":
        start = 0.0
    elif align == "center":
        start = (path_length - line_width) / 2.0
    elif align == "right":
        start = path_length - line_width
    else:
        raise TextError("Unknown alignment %r." % align)  # no-tr
    return [(g, start + m) for g, m in zip(glyphs, mids)]


def path_glyph_transform(point, tangent, glyph, baseline_offset, flip_h=False, flip_v=False):
    """Glyph axes (pen origin on the baseline) -> sketch, for a glyph whose middle sits at
    `point` on the path, the path running along `tangent` (unit 2D vector, reading
    direction). The baseline sits `baseline_offset` mm off the path along its left
    normal (0: on the path, Above; minus the ascent: hanging Below). Flip Horizontal
    mirrors the letter about its middle; Flip Vertical mirrors it across the path."""
    tx, ty = tangent
    nx, ny = -ty, tx
    t = translation(-glyph.advance / 2.0, 0.0)
    if flip_h:
        t = compose((-1.0, 0.0, 0.0, 1.0, 0.0, 0.0), t)
    offset = baseline_offset
    if flip_v:
        t = compose((1.0, 0.0, 0.0, -1.0, 0.0, 0.0), t)
        offset = -offset
    t = compose(translation(0.0, offset), t)
    t = compose((tx, nx, ty, ny, 0.0, 0.0), t)
    return compose(translation(point[0], point[1]), t)


def below_offset(font, height):
    """How far the baseline sits under the path for Placement Below (the letters hang
    under it, their ascender on the path)."""
    return -font.ascender * em_scale(font, height)
