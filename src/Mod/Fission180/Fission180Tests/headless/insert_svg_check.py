# SPDX-License-Identifier: LGPL-2.1-or-later
"""Insert SVG, one small drawing per case, sizes and lengths worked out by hand, in real FreeCAD
without a window (Fission180Tests/unit/test_insert_svg_freecad.py runs it): units and viewBox,
every shape, path data as programs write it, transforms, parts used again, what is never drawn or
hidden (svg_tidy.py).

Prints "insert svg OK|BAD <what>" and "insert svg done <n>"."""

import math
import os
import tempfile

P = 25.4 / 96  # a pixel in mm
SHEET = 'width="100mm" height="100mm" viewBox="0 0 100 100"'
_state = {"count": 0, "folder": ""}


def t(what, body, size, length=None, at=None, head=SHEET, count=None):
    """size (wide, high) in mm, length of all curves, at: the lower left corner (x, y up from the
    sheet's top left), count: how many curves."""
    from fission180 import insert

    path = os.path.join(_state["folder"], "drawing.svg")
    names = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
    with open(path, "w", encoding="utf-8") as handle:
        handle.write('<?xml version="1.0"?>\n<svg %s %s>%s</svg>' % (names, head, body))
    try:
        edges = [edge for _layer, found in insert.read_curves(path) for edge in found]
        (x0, y0), (x1, y1) = insert.curves_bounds(edges)
        total = sum(edge.Length for edge in edges)
        good = abs(x1 - x0 - size[0]) < 2e-3 and abs(y1 - y0 - size[1]) < 2e-3
        good = good and (length is None or abs(total - length) < 2e-2)
        good = good and (at is None or (abs(x0 - at[0]) < 2e-3 and abs(y0 - at[1]) < 2e-3))
        good = good and (count is None or len(edges) == count)
        text = "%.3f x %.3f, %.3f long, at %.3f, %.3f, %d curves (by hand %s, %s, %s)" % (
            (x1 - x0, y1 - y0, total, x0, y0, len(edges), size, length, at)
        )
    except Exception as exc:
        good, text = False, "%s: %s" % (type(exc).__name__, exc)
    _state["count"] += 1
    print("insert svg %s %s: %s" % ("OK" if good else "BAD", what, text), flush=True)


def main():
    _state["folder"] = tempfile.mkdtemp(prefix="fission180-svg-check-")
    R = '<rect x="10" y="20" width="40" height="20"/>'
    t("rect, 1 unit = 1 mm", R, (40, 20), 120, (10, -40))
    t(
        "viewBox twice the size",
        R,
        (20, 10),
        60,
        (5, -20),
        'width="100mm" height="100mm" viewBox="0 0 200 200"',
    )
    t(
        "viewBox that does not start at 0",
        R,
        (40, 20),
        120,
        None,
        'width="100mm" height="100mm" viewBox="10 20 100 100"',
    )
    t("px, no viewBox", R, (40 * P, 20 * P), 120 * P, (10 * P, -40 * P), 'width="100" height="100"')
    t("px, no size at all", R, (40 * P, 20 * P), 120 * P, None, " ")
    t("only a viewBox", R, (40 * P, 20 * P), 120 * P, None, 'viewBox="0 0 100 100"')
    t(
        "inches",
        R,
        (25.4 * 0.8, 25.4 * 0.4),
        None,
        None,
        'width="2in" height="2in" viewBox="0 0 100 100"',
    )
    t("cm", R, (40, 20), None, None, 'width="10cm" height="10cm" viewBox="0 0 100 100"')
    t(
        "pt",
        R,
        (40 * 25.4 / 72, 20 * 25.4 / 72),
        None,
        None,
        'width="100pt" height="100pt" viewBox="0 0 100 100"',
    )
    t(
        "wide sheet, square viewBox (kept in proportion)",
        R,
        (40, 20),
        120,
        None,
        'width="200mm" height="100mm" viewBox="0 0 100 100"',
    )
    t(
        "preserveAspectRatio none",
        R,
        (80, 20),
        None,
        None,
        'width="200mm" height="100mm" viewBox="0 0 100 100" preserveAspectRatio="none"',
    )
    t(
        "shape in mm in a px sheet",
        '<rect x="10mm" y="10mm" width="40mm" height="20mm"/>',
        (40, 20),
        120,
        None,
        'width="800" height="800"',
    )
    t("circle", '<circle cx="50" cy="50" r="10"/>', (20, 20), math.pi * 20, (40, -60), count=1)
    t("ellipse", '<ellipse cx="50" cy="50" rx="20" ry="10"/>', (40, 20), None, (30, -60))
    t(
        "rounded rect",
        '<rect x="10" y="10" width="40" height="20" rx="5"/>',
        (40, 20),
        2 * (30 + 10) + math.pi * 10,
        (10, -30),
    )
    t(
        "rounded rect, ry only over half",
        '<rect x="10" y="10" width="40" height="20" rx="30" ry="30"/>',
        (40, 20),
        None,
    )
    t("line", '<line x1="0" y1="0" x2="30" y2="40"/>', (30, 40), 50)
    t("polyline", '<polyline points="0,0 30,0 30,40"/>', (30, 40), 70)
    t("polygon", '<polygon points="0 0 30 0 30 40"/>', (30, 40), 120)
    t("path relative", '<path d="m10 10 h40 v20 h-40 z"/>', (40, 20), 120)
    t("path, numbers run together", '<path d="M10-10L50-10 50-30.5.5-30.5Z"/>', (49.5, 20.5))
    t(
        "path arc half circle",
        '<path d="M10 50 A20 20 0 0 1 50 50"/>',
        (40, 20),
        math.pi * 20,
        (10, -50),
    )
    t("arc flags run together", '<path d="M10 50 a20 20 0 0140 0"/>', (40, 20), math.pi * 20)
    t("arc too small is scaled up", '<path d="M10 50 A5 5 0 0 1 50 50"/>', (40, 20), math.pi * 20)
    t("two subpaths", '<path d="M0 0H10V10H0Z M20 20h10v10h-10z"/>', (30, 30), 80)
    t(
        "after z the pen goes back",
        '<path d="M10 10h10v10h-10z l-5 -5"/>',
        (15, 15),
        40 + math.sqrt(50),
    )
    t("cubic", '<path d="M0 0C0 20 40 20 40 0"/>', (40, 15))
    t("smooth cubic S", '<path d="M0 0C0 20 40 20 40 0S80 -20 80 0"/>', (80, 30))
    t("quadratic Q T", '<path d="M0 0Q20 20 40 0T80 0"/>', (80, 20))
    t("translate", '<g transform="translate(5,10)">' + R + "</g>", (40, 20), 120, (15, -50))
    t("rotate 90", '<g transform="rotate(90)">' + R + "</g>", (20, 40), 120)
    t(
        "rotate about a point",
        '<g transform="rotate(180 50 50)">' + R + "</g>",
        (40, 20),
        120,
        (50, -80),
    )
    t(
        "scale then translate",
        '<g transform="translate(10 0) scale(2)">' + R + "</g>",
        (80, 40),
        240,
        (30, -80),
    )
    t("matrix, skew", '<g transform="matrix(1 0 1 1 0 0)">' + R + "</g>", (60, 20))
    t(
        "groups in groups",
        '<g transform="scale(.5)"><g transform="translate(20 20)">' + R + "</g></g>",
        (20, 10),
        60,
        (15, -30),
    )
    t(
        "circle turned and squeezed",
        '<circle cx="0" cy="0" r="10" transform="translate(50 50) scale(2 1)"/>',
        (40, 20),
    )
    t(
        "use",
        "<defs><rect id='a' width='40' height='20'/></defs><use xlink:href='#a' x='10' y='20'/>",
        (40, 20),
        120,
        (10, -40),
    )
    t(
        "use with plain href, twice",
        "<rect id='a' width='10' height='20'/><use href='#a' x='30'/>",
        (40, 20),
        120,
    )
    t(
        "symbol",
        "<symbol id='a' viewBox='0 0 10 10'><rect width='10' height='10'/></symbol><use href='#a' width='20' height='20'/>",
        (20, 20),
        80,
    )
    t("defs alone draw nothing", "<defs><rect width='40' height='20'/></defs>" + R, (40, 20), 120)
    t("clip path draws nothing", "<clipPath id='c'><circle r='50'/></clipPath>" + R, (40, 20), 120)
    t(
        "mask, pattern, marker draw nothing",
        "<mask id='m'><rect width='90' height='90'/></mask><pattern id='p'><rect width='80' height='80'/></pattern><marker id='k'><rect width='70' height='70'/></marker>"
        + R,
        (40, 20),
        120,
    )
    t(
        "display none",
        "<rect width='90' height='90' display='none'/><g style='display:none'><circle r='60'/></g>"
        + R,
        (40, 20),
        120,
    )
    t(
        "nested svg",
        "<svg x='10' y='20' width='40' height='20' viewBox='0 0 80 40'><rect width='80' height='40'/></svg>",
        (40, 20),
        120,
        (10, -40),
    )
    t("text is said", '<text x="1" y="9">Hi</text>' + R, (40, 20), 120)
    t("percent rect", '<rect width="50%" height="20%"/>', (50, 20))
    t(
        "points closed by a repeated corner",
        '<path d="M0 0L10 0L10 10L0 10L0 0z"/>',
        (10, 10),
        40,
        count=4,
    )

    t("only the width given", R, (20, 10), 60, (5, -20), 'width="100mm" viewBox="0 0 200 100"')
    t("only the height given", R, (20, 10), 60, (5, -20), 'height="50mm" viewBox="0 0 200 100"')
    t(
        "100 % with a viewBox",
        R,
        (40 * P, 20 * P),
        120 * P,
        None,
        'width="100%" height="100%" viewBox="0 0 100 100"',
    )
    t(
        "100 % without one",
        R,
        (40 * P, 20 * P),
        120 * P,
        (10 * P, -40 * P),
        'width="100%" height="100%"',
    )
    t(
        "link with a transform",
        '<a transform="translate(5,10)">' + R + "</a>",
        (40, 20),
        120,
        (15, -50),
    )
    t(
        "hidden by a class",
        '<style>.n,.m{display:none}</style><rect class="n" width="90" height="90"/>' + R,
        (40, 20),
        120,
    )
    t(
        "shown inside what is hidden",
        '<g visibility="hidden"><rect width="90" height="90"/><g visibility="visible">'
        + R
        + "</g></g>",
        (40, 20),
        120,
    )
    t(
        "symbol kept in proportion, in the middle",
        "<symbol id='a' viewBox='0 0 10 10'><rect width='10' height='10'/></symbol><use href='#a' x='10' width='40' height='20'/>",
        (20, 20),
        80,
        (20, -20),
    )
    t(
        "a use of a group of uses",
        "<defs><rect id='r' width='4' height='4'/><g id='g'><use href='#r'/><use href='#r' x='10'/></g></defs><use href='#g' transform='scale(2)' y='5'/>",
        (28, 8),
        64,
        (0, -18),
    )
    t("circle of itself", "<g id='g'><use href='#g'/>" + R + "</g>", (40, 20), 120)
    t(
        "nested svg, own size in mm",
        "<svg x='10' y='20' width='40mm' height='20mm' viewBox='0 0 80 40'><rect width='80' height='40'/></svg>",
        (40, 20),
        120,
        (10 * P, -20 * P - 20),
        'width="800" height="800"',
    )
    t("only the width, no viewBox", R, (40 * P, 20 * P), 120 * P, (10 * P, -40 * P), 'width="50"')
    print("insert svg done %d" % _state["count"], flush=True)
