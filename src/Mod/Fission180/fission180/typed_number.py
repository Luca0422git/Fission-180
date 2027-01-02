# SPDX-License-Identifier: LGPL-2.1-or-later
"""Numbers as people type them, read by one rule in every box of the app:

    2.5   2,5             two and a half (a comma or a dot, whatever the computer's language)
    1,000.5   1.000,5     a thousand and a half: with both signs it is clear
    1,234,567             over a million: a sign that comes back separates thousands
    1,000   12,500        refused: a thousand for one person and one for the next, and a size a
                          thousand times wrong looks fine until the part is made
    1.000                 one: a dot alone is always the decimal point
    1 000                 refused: two numbers
    ٢٫٥   ２．５   २.५     two and a half as well: the digits and signs that an Arabic, Hindi or
                          Japanese keyboard gives are read as the western ones (western())

What is shown, saved and exported always has western digits, a point, and nothing between the
thousands: every text shown can be typed again and is the same number (number_signs.py).

Pure Python."""

import ast
import math
import re
import unicodedata
from .i18n import tr

# the signs around the digits, as the keyboards of other writings give them
_SIGNS = {
    "\u066b": ".", "\u060c": ",", "\u061b": ";", "\u066a": "%",  # Arabic: decimal sign, comma, semicolon, percent
    "\u3002": ".", "\uff61": ".", "\u3001": ",", "\uff64": ",", "\u3000": " ",  # Japanese and Chinese
    "\u2212": "-", "\u00a0": " ", "\u202f": " ",
}  # fmt: skip
_SIGNS.update((chr(c), chr(c - 0xFEE0)) for c in range(0xFF01, 0xFF5F))  # full-width
_SIGNS = {ord(sign): plain for sign, plain in _SIGNS.items()}
_SIGNS.update(dict.fromkeys(map(ord, "\u200e\u200f\u061c\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069")))
# a name keeps its letters and digits as typed; so does what stands in << >> (another part's name)
_PIECES = re.compile(r"<<.*?>>|[^\W\d]\w*|.", re.S)
_ARABIC_THOUSANDS = re.compile(r"(?<=\d)\u066c(?=\d{3}(?!\d))")  # (it has no second meaning, unlike "," and ".")
_LONG_MARK = re.compile(r"(?<!\w)\u30fc|(?<=\d)\u30fc(?=\s*[\d(])")  # what "-" gives while kana is typed


def western(text):
    """`text` with the digits and signs of other writings as the western ones: "٢٫٥" and "２．５"
    are "2.5". Names, and texts without such signs, stay as they are."""
    text = str(text if text is not None else "")
    if text.isascii():
        return text
    text = _LONG_MARK.sub("-", _ARABIC_THOUSANDS.sub("", text))

    def one(found):
        piece = found.group()
        if len(piece) > 1 or piece.isalpha():
            wide = piece.translate(_SIGNS)
            return wide if wide.isascii() and not piece.startswith("<<") else piece  # (ｍｍ is mm)
        digit = unicodedata.decimal(piece, None)
        return str(digit) if digit is not None else piece.translate(_SIGNS)

    return _PIECES.sub(one, text)


def begins_value(text, signs=".,-+*/()"):
    """True for a key that starts or goes on with a value (typed over the 3D view)."""
    key = western(text)
    return len(key) == 1 and (key.isdigit() or key in signs)


NUMBER = re.compile(r"(?:\d+(?:[.,]\d+)*(?:[.,](?!\d))?|[.,]\d+)(?:[eE][-+]?\d+)?")


def number(text):
    """A number as typed: "1000", "2,5", "1,000.5", "1.000,5". A comma before exactly three
    digits is a thousands separator for one person and a decimal point for the next: refused,
    a load a thousand times too small gives a result that looks fine."""
    text = western(text)
    digits, sep, power = text, "", ""
    for i, ch in enumerate(text):
        if ch in "eE":
            digits, sep, power = text[:i], "e", text[i + 1 :]
            break
    commas, dots = digits.count(","), digits.count(".")
    whole = digits
    if commas and dots:
        last = max(digits.rfind(","), digits.rfind("."))
        group = "," if digits[last] == "." else "."
        grouped, whole = digits[:last], digits[:last].replace(group, "") + "." + digits[last + 1 :]
        if digits.count(digits[last]) > 1 or not _groups(grouped, group):
            raise ValueError(tr("{typed} is not a number.", typed=repr(text)))
    elif commas > 1 or dots > 1:
        if not _groups(digits, "," if commas else "."):
            raise ValueError(tr("{typed} is not a number.", typed=repr(text)))
        whole = digits.replace(",", "").replace(".", "")
    elif commas:
        before, after = digits.split(",")
        if len(after) == 3 and 1 <= len(before) <= 3 and before.strip("0"):
            raise ValueError(doubt(digits))
        whole = before + "." + after
    return float(whole + sep + power)


def doubt(typed):
    """What to say about a number like "1,000": both readings, and how to type either."""
    whole, share = typed.replace(",", ""), typed.replace(",", ".")
    return tr(
        "'{typed}' can mean {thousands} or {decimal}: type it as {thousands} or as {decimal_typed}.",
        typed=typed,
        thousands=whole,
        decimal=share.rstrip("0").rstrip("."),
        decimal_typed=share,
    )


SPACED = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d|\s*/)")


def spaced(text):
    """What to say about "1 000" in `text`, or None."""
    found = SPACED.search(western(text))
    if found is None:
        return None
    typed = found.group()
    return tr("'{typed}' is not one number here: type it as {number}.", typed=typed, number=re.sub(r"\D", "", typed))


# a number with both signs, or with one that comes back: it can only be read one way
GROUPED = re.compile(
    r"[1-9]\d{0,2}(?:(?:,\d{3})+\.\d+|(?:\.\d{3})+,\d+|(?:,\d{3}){2,}|(?:\.\d{3}){2,})(?![\d.,])"
)


def dotted(text):
    """A number's text with a dot for its decimals and nothing between its thousands; the text
    itself when it is written so already. ValueError as number()."""
    text = western(text)
    if re.fullmatch(r"\d*\.?\d*(?:[eE][-+]?\d+)?", text):
        return text
    value = number(text)
    return re.sub(r"\.0$", "", repr(value))


def with_dots(text):
    """A sum or formula with every number in it written as dotted() has it."""
    return re.sub(r"(?<![\w.,])(?:%s)" % NUMBER.pattern, lambda m: dotted(m.group()), western(text))


def counted(number):
    """A big count in a sentence: "44 700 triangles" (a comma there is a decimal comma to half of the readers)."""
    return "{:,.0f}".format(number).replace(",", "\u00a0")


_SIGNED = re.compile(r"\s*([-+]?)\s*(%s)\s*" % NUMBER.pattern)


def plain(text):
    """The value of one number typed in a box, with its sign ("-2,5"); ValueError with what to
    type when it is none or can be read two ways."""
    text = western(text)
    found = _SIGNED.fullmatch(text)
    if found is None:
        raise ValueError(spaced(text) or tr("'{typed}' is not a number.", typed=text.strip()))
    value = number(found.group(2))
    return -value if found.group(1) == "-" else value


def several(text):
    """The numbers of a list typed in one box: "0; 22,5; 90", "0, 22.5, 90" (a comma with a space
    after it separates), "0,90,180". ValueError for "0,90", which can be one number or two."""
    text = western(text)
    parts = re.split(r";" if ";" in text else r",(?=\s)", text)
    if len(parts) == 1 and text.count(",") > 1 and re.fullmatch(r"[-+\d\s,]*", text):
        parts = text.split(",")
    elif len(parts) == 1 and re.fullmatch(r"\s*[-+]?\d+,\d+\s*", text):
        raise ValueError(tr("'{typed}' can be one number or two: type it as {number} or as {numbers}.",
            typed=text.strip(), number=text.strip().replace(",", "."), numbers=text.strip().replace(",", "; ")))  # fmt: skip
    return [plain(part) for part in parts if part.strip()]


def _groups(text, separator):
    first, *rest = text.split(separator)
    return bool(rest) and 1 <= len(first) <= 3 and all(len(g) == 3 for g in rest)


def worked_out(text):
    """The value of numbers with + - * / and brackets ("2*50", "1/2")."""
    text = western(text)
    problem = ValueError(tr("{typed} is not a number.", typed=repr(text.strip())))
    plain = NUMBER.sub(lambda m: repr(number(m.group())), text).strip()
    try:
        tree = ast.parse(plain, mode="eval")
    except (SyntaxError, ValueError):
        raise problem

    def value(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            return -value(node.operand) if isinstance(node.op, ast.USub) else value(node.operand)
        if isinstance(node, ast.BinOp):
            a, b = value(node.left), value(node.right)
            if isinstance(node.op, ast.Add):
                return a + b
            if isinstance(node.op, ast.Sub):
                return a - b
            if isinstance(node.op, ast.Mult):
                return a * b
            if isinstance(node.op, ast.Div) and b:
                return a / b
        raise problem

    found = value(tree.body)
    if not math.isfinite(found):
        raise problem
    return found
