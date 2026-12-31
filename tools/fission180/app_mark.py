# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Fission 180 mark, as SVG text (make_app_icons.py makes every picture of it).

A disc split in two with the spark of the split between them, on a blue sheet of graph paper (Luca's design,
2026-12-31): the left half is a sketch, with its points and the neutrons of the nucleus in its lower quarter; the right
half is the part made from it, a smooth quarter with a pocket and a quarter of a gear. Original artwork, nothing is
traced. small(): the same with fewer and thicker shapes, for SMALL_ICON pixels and less, where the detail blurs away.

Only what Qt's own SVG reader draws is used (no filters, no clip paths): the window icon is read by it. The shadows are
shapes laid over one another, and the paper's lines end at the rounded square by calculation."""

import math

SIZE = 512
C = SIZE / 2.0
EDGE, ROUND = 16.0, 112.0  # the square's distance from the picture's edge, its corners
TILT = -32.0  # degrees
GAP = 60.0  # between the halves
RADIUS = 140.0
SMALL_ICON = 32  # pixels
WHITE, INK, LINE, AMBER = "#ffffff", "#1a55ad", "#2f78cf", "#ffc45c"
SHADOW, SHADOW_STEPS = "#04163a", (4, 10, 16, 22, 28)


def at(x, y, radius, degrees):
    a = math.radians(degrees)
    return x + radius * math.cos(a), y + radius * math.sin(a)


def arc(x, y, radius, start, end, steps):
    return [at(x, y, radius, start + (end - start) * k / steps) for k in range(steps + 1)]


def path(points):
    return "M" + "L".join("%.1f %.1f" % p for p in points) + "Z"


def star(x, y, outer, inner):
    """Four points with hollow sides."""
    tips = [at(x, y, outer, -90 + 90 * k) for k in range(5)]
    d = "M%.1f %.1f" % tips[0]
    for k in range(4):
        d += "Q%.1f %.1f %.1f %.1f" % (at(x, y, inner, -45 + 90 * k) + tips[k + 1])
    return d + "Z"


def half_disc(side, radius, gap):
    """The path of one half (-1 left, 1 right), its flat side `gap` / 2 from the middle."""
    x = C + side * gap / 2
    return "M%.1f %.1fA%.1f %.1f 0 0 %d %.1f %.1fZ" % (x, C - radius, radius, radius, side > 0, x, C + radius)


def gear_rim(x, y, root, tip, start, teeth):
    """The rim of a quarter of a gear, clockwise from `start` degrees."""
    points, step = [], 90.0 / teeth
    for k in range(teeth):
        middle = start + (k + 0.5) * step
        points += arc(x, y, root, middle - step / 2, middle - step * 0.31, 3)
        points += arc(x, y, tip, middle - step * 0.19, middle + step * 0.19, 3)
        points += arc(x, y, root, middle + step * 0.31, middle + step / 2, 3)
    return points


def swept(points, way):
    """One path of all that the outline `points` covers on its way along `way`: its thickness."""
    moved = [(x + way[0], y + way[1]) for x, y in points]
    pieces = [moved]
    for k, a in enumerate(points):
        b, c, d = points[k - 1], moved[k - 1], moved[k]
        turn = sum(p[0] * q[1] - q[0] * p[1] for p, q in ((a, b), (b, c), (c, d), (d, a)))
        pieces.append([a, b, c, d] if turn > 0 else [d, c, b, a])  # (all the same way round: none cancels another)
    return "".join(path(piece) for piece in pieces)


def shadow(d):
    return "".join(
        '<path d="%s" transform="translate(0 8)" fill="%s" fill-opacity=".07" stroke="%s" stroke-opacity=".07"'
        ' stroke-width="%d" stroke-linejoin="round"/>' % (d, SHADOW, SHADOW, width)
        for width in SHADOW_STEPS
    )


def paper():
    """The lines of the graph paper: every fourth one stronger."""
    thin, thick = "", ""
    for k in range(1, 16):
        place = EDGE + 30.0 * k
        near = min(place - EDGE, SIZE - EDGE - place)
        start = EDGE + (ROUND - math.sqrt(ROUND**2 - (ROUND - near) ** 2) if near < ROUND else 0.0)
        line = "M%g %.1fV%.1fM%.1f %gH%.1f" % (place, start, SIZE - start, start, place, SIZE - start)
        if k % 4:
            thin += line
        else:
            thick += line
    return ('<path d="%s" stroke="#fff" stroke-opacity=".16" stroke-width="2"/>'
            '<path d="%s" stroke="#fff" stroke-opacity=".3" stroke-width="3"/>' % (thin, thick))


def _ball(name, light, middle, dark):
    return ('<radialGradient id="%s" cx=".5" cy=".5" r=".62" fx=".34" fy=".28"><stop offset="0" stop-color="%s"/>'
            '<stop offset=".55" stop-color="%s"/><stop offset="1" stop-color="%s"/></radialGradient>'
            % (name, light, middle, dark))


DEFS = (
    '<linearGradient id="bg" x1="0" y1="0" x2=".35" y2="1"><stop offset="0" stop-color="#5bb4ff"/>'
    '<stop offset=".5" stop-color="#2b7fe0"/><stop offset="1" stop-color="#123f8f"/></linearGradient>'
    '<linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".28"/>'
    '<stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient>'
    '<linearGradient id="steel" gradientUnits="userSpaceOnUse" x1="250" y1="110" x2="400" y2="400">'
    '<stop offset="0" stop-color="#fff"/><stop offset=".5" stop-color="#e6f0fc"/><stop offset="1" stop-color="#a9c8ec"/>'
    "</linearGradient>"
    '<radialGradient id="glow"><stop offset="0" stop-color="#ffe9b0" stop-opacity=".95"/>'
    '<stop offset=".35" stop-color="#ffb347" stop-opacity=".55"/><stop offset="1" stop-color="#ff8a1f" stop-opacity="0"/>'
    "</radialGradient>"
    '<radialGradient id="spark"><stop offset="0" stop-color="#fffbe8"/><stop offset=".45" stop-color="#ffd261"/>'
    '<stop offset="1" stop-color="#ff9a26"/></radialGradient>'
    + _ball("white", "#ffffff", "#e3eefb", "#8fb4e0")
    + _ball("blue", "#dff0ff", "#86c0fa", "#3174c6")
    + _ball("amber", "#fff3cf", "#ffc45c", "#e8851a")
)


def _document(body, about, lines=""):
    square = 'x="%g" y="%g" width="%g" height="%g" rx="%g"'
    whole = square % (EDGE, EDGE, SIZE - 2 * EDGE, SIZE - 2 * EDGE, ROUND)
    rim = square % (EDGE + 2.5, EDGE + 2.5, SIZE - 2 * EDGE - 5, SIZE - 2 * EDGE - 5, ROUND - 2.5)
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="64" height="64">' % (SIZE, SIZE),
        "  <!-- Fission 180 application icon%s: a sketch with the neutrons of the nucleus and the part made from it, split" % about,
        "       in two. Original artwork, generated by tools/fission180/make_app_icons.py (LGPL-2.1-or-later). -->",
        "  <defs>%s</defs>" % DEFS,
        '  <rect %s fill="url(#bg)"/>%s' % (whole, lines),
        '  <rect %s fill="url(#sheen)"/>' % whole,
        body,
        '  <rect %s fill="none" stroke="#fff" stroke-opacity=".22" stroke-width="5"/>' % rim,
        "</svg>",
        "",
    ])


def _balls(spots, radius):
    return "".join('<circle cx="%.1f" cy="%.1f" r="%g" fill="url(#%s)"/>' % (x, y, radius, kind) for x, y, kind in spots)


def full():
    left, right, r = C - GAP / 2, C + GAP / 2, RADIUS
    body = ['  <g transform="rotate(%g %g %g)">' % (TILT, C, C)]
    # the sketch
    body.append('  <path d="%s" fill="#bfe0ff" fill-opacity=".2"/>' % half_disc(-1, r, GAP))
    ball, spots = 28.5, [at(left - 10, C, 34.0, 128) + ("white",)]  # (this one half behind the spark)
    for ring, (away, count) in enumerate(((97.0, 4), (62.0, 2))):
        first = math.degrees(math.asin((ball + 5.0) / away)) - 6 * ring
        for k in range(count):
            spots.append(at(left - 5, C, away, 90 + first + (90 - 2 * first) * k / (count - 1)) + ("blue" if (ring + k) % 2 else "white",))
    spots = [spots[k] for k in (0, 1, 4, 3, 2, 6, 5)]  # (the later ones lie in front)
    body.append("  " + "".join('<circle cx="%.1f" cy="%.1f" r="%g" fill="%s" fill-opacity=".1"/>' % (x, y + 6, ball + e, SHADOW)
                               for x, y, _ in spots for e in (1, 4, 8)))
    body.append("  " + _balls(spots, ball))
    body.append('  <path d="%s" fill="none" stroke="%s" stroke-width="10" stroke-linejoin="round"/>' % (half_disc(-1, r, GAP), WHITE))
    body.append('  <path d="M%g %gH%g" stroke="#ffd98a" stroke-width="6" stroke-dasharray="18 10"/>' % (left - r + 18, C, left - 6))
    for x, y, side, colour in ((left, C - r, 28, WHITE), (left, C + r, 28, WHITE), (left - r, C, 24, AMBER)):
        body.append('  <rect x="%g" y="%g" width="%g" height="%g" fill="%s" stroke="%s" stroke-width="6"/>'
                    % (x - side / 2, y - side / 2, side, side, colour, INK))
    # the part: a smooth quarter, then the gear's
    outline = arc(right, C, r, -90, 0, 24) + gear_rim(right, C, r - 15, r + 17, 0, 3)
    down = at(0, 0, 26.0, 60 - TILT)  # (its thickness goes down in the picture, and a little to the right)
    body.append("  " + shadow(path(outline)))
    body.append('  <path d="%s" fill="#6f9bd0"/>' % swept(outline, down))
    body.append('  <path d="%s" fill="url(#steel)" stroke="%s" stroke-width="3" stroke-linejoin="round"/>' % (path(outline), WHITE))
    pocket = [(right + 22, C - 20)] + arc(right + 22, C - 20, r - 52, -90, 0, 16)
    body.append('  <path d="%s" fill="#cfe2f7" stroke="#8fb5e2" stroke-width="4" stroke-linejoin="round"/>' % path(pocket))
    body.append('  <path d="M%g %gH%g" stroke="#7ea8d8" stroke-width="5"/>' % (right, C, right + r - 15))
    body.append('  <path d="M%.1f %.1fA%g %g 0 0 1 %.1f %.1f" fill="none" stroke="%s" stroke-opacity=".5" stroke-width="6"/>'
                % (at(right, C, r - 36, 2) + (r - 36, r - 36) + at(right, C, r - 36, 90) + (LINE,)))
    for degrees in (22, 68):
        body.append('  <circle cx="%.1f" cy="%.1f" r="13" fill="#1f63bd"/>' % at(right, C, r - 66, degrees))
    body.append("  </g>")
    # the split, and what flies off
    body.append('  <circle cx="%g" cy="%g" r="89" fill="url(#glow)"/>' % (C, C))
    body.append('  <path d="%s" fill="url(#spark)"/>' % star(C, C, 66, 13))
    body.append("  " + _balls(((420, 92, "amber"),), 18) + _balls(((92, 436, "amber"),), 14)
                + '<circle cx="380" cy="60" r="6" fill="#ffd98a"/><circle cx="130" cy="462" r="5" fill="#ffd98a"/>')
    return _document("\n".join(body), "", "\n  " + paper())


def small():
    gap, r = 48.0, 172.0
    left, right, line = C - gap / 2, C + gap / 2, 30.0
    outline = arc(right, C, r, -90, 0, 24) + gear_rim(right, C, r - 38, r + 12, 0, 2)
    body = ['  <g transform="rotate(%g %g %g)">' % (TILT, C, C)]
    body.append('  <path d="%s" fill="#bfe0ff" fill-opacity=".25" stroke="%s" stroke-width="%g" stroke-linejoin="round"/>'
                % (half_disc(-1, r - line / 2, gap + line), WHITE, line))
    for x, y, colour in ((left - 62, C + 98, "#8ccaff"), (left - 110, C + 38, WHITE), (left - 52, C + 30, "#8ccaff")):
        body.append('  <circle cx="%g" cy="%g" r="36" fill="%s"/>' % (x, y, colour))
    body.append('  <path d="%s" fill="%s"/>' % (path(outline), WHITE))
    body.append("  </g>")
    body.append('  <path d="%s" fill="#ffb52e"/>' % star(C, C, 104, 26))
    return _document("\n".join(body), " for small sizes")


def layers():
    """The simple mark in one colour, for printing: [(outline, inked)], drawn one over the other (not inked: the ground
    shows again). The spark stands free of the halves by a gap."""

    def turned(points):
        a = math.radians(TILT)
        return [(C + (x - C) * math.cos(a) - (y - C) * math.sin(a), C + (x - C) * math.sin(a) + (y - C) * math.cos(a))
                for x, y in points]

    def spark(outer, inner):
        points = []
        for k in range(4):
            a, b, c = at(C, C, outer, -90 + 90 * k), at(C, C, inner, -45 + 90 * k), at(C, C, outer, 90 * k)
            for i in range(12):
                s = i / 12.0
                points.append(tuple((1 - s) ** 2 * a[n] + 2 * s * (1 - s) * b[n] + s * s * c[n] for n in (0, 1)))
        return points

    left, right, r, wall = C - 24, C + 24, 172.0, 34.0
    inner = [(x, y) for x, y in arc(left, C, r - wall, 90, 270, 48) if x < left - wall]
    out = [(turned(arc(left, C, r, 90, 270, 48)), True), (turned(inner), False)]
    out += [(turned(arc(left + x, C + y, 34, 0, 360, 24)), True) for x, y in ((-70, 86), (-108, 14))]
    out.append((turned(arc(right, C, r, -90, 0, 24) + gear_rim(right, C, r - 38, r + 12, 0, 2)), True))
    return out + [(spark(104, 38), False), (spark(82, 15), True)]
