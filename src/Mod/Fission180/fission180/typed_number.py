# SPDX-License-Identifier: LGPL-2.1-or-later
"""Numbers as people type them where a wrong one gives a result that looks fine (loads, a
material's strength): "1,000" is a thousand for one person and one for the next. Pure Python."""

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
            raise ValueError(
                "%s can mean a thousand times more or less: type %s%s, or %s.%s."
                % (digits, before, after, before, after)
            )
        whole = before + "." + after
    return float(whole + sep + power)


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
