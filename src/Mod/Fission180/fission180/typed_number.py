# SPDX-License-Identifier: LGPL-2.1-or-later
"""Numbers as people type them, read by one rule in every box of the app:

    2.5   2,5             two and a half (a comma or a dot, whatever the computer's language)
    1,000.5   1.000,5     a thousand and a half: with both signs it is clear
    1,234,567             over a million: a sign that comes back separates thousands
    1,000   12,500        refused: a thousand for one person and one for the next, and a size a
                          thousand times wrong looks fine until the part is made
    1.000                 one: a dot alone is always the decimal point
    1 000                 refused: two numbers

Pure Python."""

import ast
import math
import re

NUMBER = re.compile(r"(?:\d+(?:[.,]\d+)*(?:[.,](?!\d))?|[.,]\d+)(?:[eE][-+]?\d+)?")


def number(text):
    """A number as typed: "1000", "2,5", "1,000.5", "1.000,5". A comma before exactly three
    digits is a thousands separator for one person and a decimal point for the next: refused,
    a load a thousand times too small gives a result that looks fine."""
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
            raise ValueError("%r is not a number." % text)
    elif commas > 1 or dots > 1:
        if not _groups(digits, "," if commas else "."):
            raise ValueError("%r is not a number." % text)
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
    return "'%s' can mean %s or %s: type it as %s or as %s." % (
        typed,
        whole,
        share.rstrip("0").rstrip("."),
        whole,
        share,
    )


SPACED = re.compile(r"(?<![\d.,])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d|\s*/)")


def spaced(text):
    """What to say about "1 000" in `text`, or None."""
    found = SPACED.search(text)
    if found is None:
        return None
    typed = found.group()
    return "'%s' is not one number here: type it as %s." % (typed, re.sub(r"\D", "", typed))


# a number with both signs, or with one that comes back: it can only be read one way
GROUPED = re.compile(
    r"[1-9]\d{0,2}(?:(?:,\d{3})+\.\d+|(?:\.\d{3})+,\d+|(?:,\d{3}){2,}|(?:\.\d{3}){2,})(?![\d.,])"
)


def dotted(text):
    """A number's text with a dot for its decimals and nothing between its thousands; the text
    itself when it is written so already. ValueError as number()."""
    if re.fullmatch(r"\d*\.?\d*(?:[eE][-+]?\d+)?", text):
        return text
    value = number(text)
    return re.sub(r"\.0$", "", repr(value))


def with_dots(text):
    """A sum or formula with every number in it written as dotted() has it."""
    return re.sub(r"(?<![\w.,])(?:%s)" % NUMBER.pattern, lambda m: dotted(m.group()), text)


_SIGNED = re.compile(r"\s*([-+]?)\s*(%s)\s*" % NUMBER.pattern)


def plain(text):
    """The value of one number typed in a box, with its sign ("-2,5"); ValueError with what to
    type when it is none or can be read two ways."""
    text = str(text if text is not None else "").replace("\u2212", "-")
    found = _SIGNED.fullmatch(text)
    if found is None:
        raise ValueError(spaced(text) or "'%s' is not a number." % text.strip())
    value = number(found.group(2))
    return -value if found.group(1) == "-" else value


def _groups(text, separator):
    first, *rest = text.split(separator)
    return bool(rest) and 1 <= len(first) <= 3 and all(len(g) == 3 for g in rest)


def worked_out(text):
    """The value of numbers with + - * / and brackets ("2*50", "1/2")."""
    problem = ValueError("%r is not a number." % text.strip())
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
