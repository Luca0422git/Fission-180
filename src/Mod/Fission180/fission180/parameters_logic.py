# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fusion's formula functions that FreeCAD does not have, written with what it has, and shown back as
typed. Pure Python, unit tested (test_parameters_logic.py).

    if(Width > 30 mm; 5 mm; 9 mm)   Width > 30 mm ? 5 mm : 9 mm
    and(a; b), or(a; b), not(a)     (a) * (b), (a) + (b) > 0, (a) == 0: a comparison is 1 or 0.
                                    (Never a "? :" inside a condition: FreeCAD writes it to the
                                    file without its brackets, and it means something else then)
    sign(x)                         0 for a negative number, 1 for others (Autodesk's Parameters
                                    reference: "returns 0 if negative, 1 if positive")
    log(x), ln(x)                   log10(x), log(x): FreeCAD's log is the natural logarithm. Until
                                    2026-12-22 Fission 180's was too: log(100) was 4.605, not 2. A
                                    formula made before keeps its value and is shown as ln(x) now.

if() with comparisons is in Autodesk's Design help; and(), or(), not() and a single "=" in a condition are
taken too (not confirmed there).
"""

import re
from .i18n import tr

LOGIC = {"if": (3, 3), "and": (2, 99), "or": (2, 99), "not": (1, 1), "sign": (1, 1)}
_CALLED = re.compile(r"(?<![\w.])(if|and|or|not|sign|random)\s*\(")
_LONE_EQUALS = re.compile(r"(?<![=<>!])=(?!=)")
HOW = {
    "if": "if(Width > 30 mm; 5 mm; 9 mm)",  # no-tr
    "and": "and(A > 1; B > 1)",
    "or": "or(A > 1; B > 1)",
    "not": "not(A > 1)",
    "sign": "sign(A)",
}


def to_plain(text, parse, error):
    """`text` with those functions written as FreeCAD's conditions. `parse(text)`: the formula's
    tree (parameters_core._Parser); `error`: the class to raise with a sentence."""
    if not _CALLED.search(text) or "<<" in text:
        return text
    if re.search(r"(?<![\w.])(if|and|or|not)\s*\(", text):
        text = _LONE_EQUALS.sub("==", text)

    def written(node):
        out, last = [], node.start
        for part in node.parts:
            out.append(text[last : part.start])
            out.append(written(part))
            last = part.end
        out.append(text[last : node.end])
        whole = "".join(out)
        if node.kind != "call" or node.name not in LOGIC:
            if node.kind == "call" and node.name == "random":
                raise error(tr("random() would change the part at every edit; type a number instead."))
            return whole
        few, most = LOGIC[node.name]
        if not few <= len(node.parts) <= most:
            raise error(tr("{function} is written like this: {example}.", function=node.name, example=HOW[node.name]))
        args = [written(part) for part in node.parts]
        if node.name == "sign":
            return "(((%s) >= 0 * (%s)) * 1)" % (args[0], args[0])
        if node.name == "if":
            return "(%s ? %s : %s)" % tuple(args)
        true = [
            arg if _is_test(part) else "((%s) != 0)" % arg for part, arg in zip(node.parts, args)
        ]
        if node.name == "not":
            return "((%s) == 0)" % true[0]
        joined = (" * " if node.name == "and" else " + ").join("(%s)" % arg for arg in true)
        return "(%s)" % joined if node.name == "and" else "((%s) > 0)" % joined

    return written(parse(text))


_LOG = re.compile(r"(?<![\w.])(log10|log)(\s*\()")


def logs_shown(text):
    return _LOG.sub(lambda m: ("log" if m.group(1) == "log10" else "ln") + m.group(2), text)


def logs_plain(text):
    """For a formula handed to FreeCAD unread."""
    return re.sub(
        r"(?<![\w.])(log|ln)(\s*\()",
        lambda m: ("log10" if m.group(1) == "log" else "log") + m.group(2),
        text,
    )


def _bare(node):
    while node.kind == "paren":
        node = node.parts[0]
    return node


def shown(text, parse):
    """A formula in FreeCAD's spelling as a person typed it (or would)."""
    text = logs_shown(text)
    if not re.search(r"[?<>]|==|!=", text):
        return text
    try:
        tree = parse(text)
    except Exception:
        return text

    def is_number(node, number):
        node = _bare(node)
        return node.kind == "number" and node.unit is None and node.text in (number, number + ".0")

    def plain(node):
        node = _bare(node)
        return re.sub(r"\s+", "", text[node.start : node.end])

    def tests(node, op):
        """The tests joined by `op`, or None when `node` is no such row."""
        node = _bare(node)
        if node.kind == "bin" and node.op == op:
            left, right = tests(node.parts[0], op), tests(node.parts[1], op)
            return left + right if left and right else None
        return [node] if _is_test(node) or _is_row(node) else None

    def logic(node):
        """The function that made this comparison or product, or None."""
        if node.kind == "bin" and node.op == "*":
            test = _bare(node.parts[0])
            if test.kind == "compare" and test.op == ">=":
                right = _bare(test.parts[1])
                if right.kind == "bin" and right.op == "*" and is_number(right.parts[0], "0"):
                    if plain(test.parts[0]) == plain(right.parts[1]):
                        one = _bare(node.parts[1])
                        if one.kind == "number" and one.text in ("1", "1.0"):
                            unit = "" if one.unit is None else " * " + written(one)
                            return "sign(%s)%s" % (written(_bare(test.parts[0])), unit)
            row = tests(node, "*")
            return "and(%s)" % "; ".join(written(one) for one in row) if row else None
        if node.kind == "compare" and is_number(node.parts[1], "0"):
            left = _bare(node.parts[0])
            if node.op == ">" and left.kind == "bin" and left.op == "+":
                row = tests(left, "+")
                return "or(%s)" % "; ".join(written(one) for one in row) if row else None
            if node.op == "==" and (_is_test(left) or _is_row(left)):
                return "not(%s)" % written(left)
        return None

    def written(node):
        inner = _bare(node)
        if node.kind == "paren":
            found = written(inner) if inner.kind in ("cond", "bin", "compare") else None
            if inner.kind == "cond" or (found and logic(inner)):
                return found
        if node.kind == "cond":
            return "if(%s; %s; %s)" % tuple(written(_bare(p)) for p in node.parts)
        found = logic(node)
        if found:
            return found
        out, last = [], node.start
        for part in node.parts:
            out.append(text[last : part.start])
            out.append(written(part))
            last = part.end
        out.append(text[last : node.end])
        return "".join(out)

    return text[: tree.start] + written(tree) + text[tree.end :]


def if_in_condition(node, inside=False):
    """FreeCAD writes "(a ? b : c) == 1 ? d : e" to the file without the brackets: opened again, it was
    another formula, and the size another one. Such a formula is refused."""
    if node.kind == "cond":
        if inside or if_in_condition(node.parts[0], True):
            return True
        return any(if_in_condition(part) for part in node.parts[1:])
    return any(if_in_condition(part, inside) for part in node.parts)


def _is_test(node):
    """A comparison, or and() / or() / not(): 1 or 0 as it is."""
    node = _bare(node)
    return node.kind == "compare" or (node.kind == "call" and node.name in ("and", "or", "not"))


def _is_row(node):
    """Comparisons multiplied: what and() became."""
    node = _bare(node)
    if node.kind != "bin" or node.op != "*":
        return False
    return all(_is_test(part) or _is_row(part) for part in node.parts)
