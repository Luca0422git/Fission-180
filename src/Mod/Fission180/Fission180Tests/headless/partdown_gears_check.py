# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's gear() in FreeCAD without a window: two of them mesh, and they follow a changed parameter or text. Run by
Fission180Tests/unit/test_partdown_freecad.py. Prints "partdown OK|BAD <what>" per check and "partdown gears done <n>"."""

import traceback

import FreeCAD as App

from . import partdown_follow_check as follow_check
from .partdown_build_check import built, solid
from .partdown_follow_check import follows, new_text, say, text_of


def gears():
    follows("a gear, its module", "a = gear(9, module: p) - circle(d: 4)", 1, 1.5, back=True)
    follows("a gear, its teeth", "a = gear(n, module: 2, arcs: true) - circle(d: 8)", 9, 11, "n", True)
    follows("a gear, turned", "a = gear(10, module: 2, turn: t) - circle(d: 8, center: [3, 0])", 0, 4, "t")
    follows("a ring", "a = circle(d: 40) - gear(14, module: p, inside: true)", 2, 1.8)
    turned = "a = move(turn(gear(9, module: 1), t), by: [20, 5]) + circle(d: 4)"
    follows("a gear moved and turned", turned, 10, 25, "t")


def meshing():
    """Two gears at their right distance run through each other nowhere and all but touch, at every angle."""
    module = 2.0  # (the ring's teeth are steeper: at 20 degrees so small a pair would need an undercut)
    for what, first, second, inside, steep in (("two gears", 12, 17, False, 20), ("a pinion in its ring", 16, 36, True, 25)):
        shapes = []
        for count in (first, second):
            ring = inside and count == second
            text = "gear(%d, module: %g, pressure_angle: %d deg%s)" % (count, module, steep, ", inside: true" if ring else "")
            text = "b = circle(d: 90)\nc = %s\na = b - c" % text if ring else "a = " + text
            doc, made = built({"a.part": text_of(text)})
            shapes.append(solid(made).copy())
            App.closeDocument(doc.Name)
        apart = module * (second - first if inside else second + first) / 2.0
        worst, gap = 0.0, 0.0
        for k in range(2):
            angle = 360.0 / first * k / 3.0  # (a third of a tooth further)
            one, other = shapes[0].copy(), shapes[1].copy()
            # a tooth stands on +x of both (of a ring: a gap); outside, the other one gets a gap at 180 degrees
            half = 0.0 if inside or second % 2 else 180.0 / second
            other.rotate(App.Vector(), App.Vector(0, 0, 1), half + (1 if inside else -1) * angle * first / second)
            one.rotate(App.Vector(), App.Vector(0, 0, 1), angle)
            other.translate(App.Vector(-apart if inside else apart, 0, 0))
            worst, gap = max(worst, one.common(other).Volume), max(gap, one.distToShape(other)[0])
        # The flats of a flank lie up to 0.016 modules inside its curve: two gears are that much apart, and the teeth
        # of a ring, which stand outside the curve, reach that much into the pinion (over a flank of 2.25 modules).
        deep = 5 * 2.25 * module * 0.016 * module if inside else 0.02
        say(worst < deep and gap < 0.032 * module, "%s: %.4f mm3 in each other, %.4f mm apart" % (what, worst, gap))


def said():
    """It tells what the language does not write down, as a note; a changed text."""
    from fission180.partdown import plan

    source = {"files": {"a.part": text_of("a = gear(20, module: 1)")}, "main": "a.part", "left_out": []}
    found = plan.make(source)["findings"]
    say([f["level"] for f in found] == ["note"] and "gear" in found[0]["reason"], "what a gear() tells: %s" % found)
    new_text((
        ("a gear with more teeth", "a = gear(9, module: 2) - circle(d: 5)", "gear(9", "gear(10"),
        ("a gear with larger teeth", "a = gear(9, module: 2) - circle(d: 5)", "module: 2", "module: 1.75"),
    ))  # fmt: skip


def main():
    for check in (gears, meshing, said):
        try:
            check()
        except Exception:
            say(False, "%s: %s" % (check.__name__, traceback.format_exc()[-1500:].replace("\n", " / ")))
        for doc in list(App.listDocuments().values()):
            App.closeDocument(doc.Name)
    print("partdown gears done %d" % follow_check._checks["n"], flush=True)
