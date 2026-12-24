# SPDX-License-Identifier: LGPL-2.1-or-later
# GENERATIVE DESIGN workspace icons: a part grown between the bosses that are kept. Run inside
# make_icons.py's namespace (poly, circle, path, ... are its helpers). Original artwork in the
# style of the existing icons.
# flake8: noqa

GEN_KEEP = "#3cc46a"
GEN_AVOID = "#e5584b"
GEN_START = "#f2c94c"


def _boss(cx, cy, r, color):
    return circle(cx, cy, r, color, DARK, 1.0) + circle(cx, cy, r * 0.42, DARK)


def _web(color=BLUE[1], dark=BLUE[2], w=5.0):
    """Branches from two bosses below to one above, as they grow."""
    return (
        path("M11 37 C14 26 19 25 23 21 C27 17 31 15 36 11", dark, w + 1.6)
        + path("M37 38 C35 29 27 28 23 21", dark, w + 1.6)
        + path("M37 38 C39 28 39 20 36 11", dark, w + 1.6)
        + path("M11 37 C14 26 19 25 23 21 C27 17 31 15 36 11", color, w)
        + path("M37 38 C35 29 27 28 23 21", color, w * 0.8)
        + path("M37 38 C39 28 39 20 36 11", color, w * 0.8)
    )


@icon("workspace_generative")
def _():
    return _web() + _boss(11, 37, 6.5, GREY[0]) + _boss(37, 38, 6.5, GREY[0]) + _boss(36, 11, 7, GREY[0])


@icon("gen_study")
def _():
    return _web(GREY[1], GREY[2]) + _boss(11, 37, 6.5, GEN_KEEP) + _boss(37, 38, 6.5, GEN_KEEP) + _boss(36, 11, 7, GEN_KEEP)


@icon("gen_new_study")
def _():
    return (
        _web(GREY[1], GREY[2])
        + _boss(11, 37, 6.5, GEN_KEEP)
        + _boss(36, 11, 7, GEN_KEEP)
        + plus_badge(37, 37, 8.5)
    )


@icon("gen_keep")
def _():
    # a boss that stays, ticked
    return (
        block(-9, -9, 0, 18, 18, 9, ("#8fe3ac", "#5fd487", GEN_KEEP), 22, 31)
        + ellipse(22, 22, 6, 3.4, DARK)
        + circle(37, 12, 8, GEN_KEEP)
        + path("M33 12 L36 15.2 L41 8.6", WHITE, 2.6)
    )


@icon("gen_avoid")
def _():
    # a body the part goes round
    return (
        block(-7, -7, 0, 14, 14, 13, ("#f3a59d", "#ec7d72", GEN_AVOID), 22, 31)
        + path("M5 40 C4 14 18 5 27 6", GREY[1], 4.0)
        + circle(37, 13, 8, GEN_AVOID)
        + line(32.6, 13, 41.4, 13, WHITE, 2.8)
    )


@icon("gen_start")
def _():
    # a rough block with the part in it
    return (
        block(-13, -10, 0, 26, 20, 14, ("#f8e2a0", "#f4d376", GEN_START), 24, 32)
        + path("M13 27 C18 20 24 29 34 20", DARK, 4.6)
        + path("M13 27 C18 20 24 29 34 20", BLUE[1], 2.6)
    )


@icon("gen_symmetry")
def _():
    return (
        path("M19 8 C6 14 6 32 19 40", BLUE[2], 5.0)
        + path("M29 8 C42 14 42 32 29 40", GREY[2], 5.0)
        + line(24, 4, 24, 44, GOLD[1], 2.0, 'stroke-dasharray="4 3.4"')
    )


@icon("gen_space")
def _():
    # the room round the kept bosses
    edge = 'stroke="%s" stroke-width="1.6" stroke-dasharray="3 2.4"' % BLUE[1]
    c = lambda a, b, h: iso(a, b, h, 24, 33, 1.0)  # noqa: E731
    top = [c(-14, -11, 18), c(14, -11, 18), c(14, 11, 18), c(-14, 11, 18)]
    left = [c(-14, 11, 0), c(14, 11, 0), c(14, 11, 18), c(-14, 11, 18)]
    right = [c(14, -11, 0), c(14, 11, 0), c(14, 11, 18), c(14, -11, 18)]
    return (
        _boss(15, 27, 5.2, GEN_KEEP)
        + _boss(33, 27, 5.2, GEN_KEEP)
        + poly(top, BLUE[1], 'fill-opacity="0.30" ' + edge)
        + poly(left, BLUE[1], 'fill-opacity="0.20" ' + edge)
        + poly(right, BLUE[1], 'fill-opacity="0.12" ' + edge)
    )


@icon("gen_objective")
def _():
    # a balance: the part's weight against what it carries
    return (
        line(24, 8, 24, 40, GREY[1], 2.6)
        + line(14, 41, 34, 41, GREY[1], 3.0)
        + line(8, 16, 40, 10, GREY[0], 2.6)
        + path("M2 28 L8 16 L14 28", GREY[2], 1.6)
        + path("M34 22 L40 10 L46 22", GREY[2], 1.6)
        + path("M1.5 28 A6.5 6 0 0 0 14.5 28 Z", GOLD[2], 1.0, GOLD[1])
        + path("M33.5 22 A6.5 6 0 0 0 46.5 22 Z", BLUE[2], 1.0, BLUE[1])
        + circle(24, 12.8, 2.6, ORANGE)
    )


@icon("gen_ways")
def _():
    # layers of a print below, a cutter above
    return (
        poly([(6, 40), (42, 40), (39, 36), (9, 36)], ORANGE)
        + poly([(9, 35), (39, 35), (36, 31), (12, 31)], "#e89050")
        + poly([(12, 30), (36, 30), (34, 26), (14, 26)], ORANGE)
        + rect(20, 3, 8, 9, GREY[2])
        + rect(21, 12, 6, 11, GREY[0])
        + line(21.6, 15.5, 26.4, 13, DARK, 1.4)
        + line(21.6, 20, 26.4, 17.5, DARK, 1.4)
    )


@icon("gen_generate")
def _():
    return (
        _web()
        + _boss(11, 37, 6.0, GEN_KEEP)
        + _boss(36, 11, 6.5, GEN_KEEP)
        + circle(36, 36, 9.5, GREEN)
        + poly([(33, 30.5), (33, 41.5), (42, 36)], WHITE)
    )


@icon("gen_outcome")
def _():
    return _web() + _boss(11, 37, 6.0, BLUE[0]) + _boss(37, 38, 6.0, BLUE[0]) + _boss(36, 11, 6.5, BLUE[0])


@icon("gen_explore")
def _():
    # outcomes beside each other, one chosen
    def card(x, y, color, w=1.4, bend=0):
        return (
            rect(x, y, 18, 17, DARK, 2, 'stroke="%s" stroke-width="%.1f"' % (color, w))
            + path("M%.1f %.1f q%.1f -9 10 -9" % (x + 4, y + 13, bend), BLUE[1], 3.0)
        )

    return card(4, 6, GREY[2]) + card(26, 6, GREEN, 2.6, 8) + card(4, 27, GREY[2], 1.4, 5) + card(26, 27, GREY[2], 1.4, 2)


@icon("gen_make")
def _():
    # the outcome into the design
    return _web() + _boss(11, 37, 6.0, GREY[0]) + _boss(36, 11, 6.5, GREY[0]) + arrow(37, 24, 37, 43, GREEN, 3.4, 7.5)
