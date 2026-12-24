# SPDX-License-Identifier: LGPL-2.1-or-later
# More icons of the ELECTRONICS workspace's SCHEMATIC tab (electronics_sch_ui.py). Run inside make_icons.py's namespace after
# icons_electronics.py (its helpers are used here). Original artwork.
# flake8: noqa


def _es_chip(x, y, w, h, pins=3):
    step = h / (pins + 1)
    legs = "".join(line(x - 5, y + step * (n + 1), x, y + step * (n + 1)) + line(x + w, y + step * (n + 1), x + w + 5, y + step * (n + 1)) for n in range(pins))
    return legs + rect(x, y, w, h, E_CHIP[1], 2, 'stroke="%s" stroke-width="2"' % STROKE)


def _es_tag(x, y, w=15, h=9, color=None):
    c = color or BLUE[1]
    return poly([(x, y), (x + 4, y - h / 2), (x + w, y - h / 2), (x + w, y + h / 2), (x + 4, y + h / 2)], c)


@icon("elec_module")
def _():
    return rect(7, 9, 24, 20, E_CHIP[1], 2, 'stroke="%s" stroke-width="2"' % STROKE) + rect(19, 20, 23, 21, DARK, 2, 'stroke="%s" stroke-width="2.2"' % BLUE[1]) + line(24, 27, 37, 27, BLUE[1], 2) + line(24, 33, 33, 33, BLUE[1], 2)


@icon("elec_port")
def _():
    return rect(5, 8, 20, 32, E_CHIP[1], 2, 'stroke="%s" stroke-width="2"' % STROKE) + poly([(17, 19), (31, 19), (37, 24), (31, 29), (17, 29)], BLUE[1]) + line(37, 24, 45, 24)


@icon("elec_attribute")
def _():
    rows = "".join(rect(6, y, 13, 8, GREY[2], 1) + rect(21, y, 21, 8, c, 1) for y, c in ((8, GREY[0]), (19, BLUE[1]), (30, GREY[0])))
    return rows


@icon("elec_replace")
def _():
    return _e_resistor(11, 13, 14, 7, GREY[2]) + _e_resistor(23, 35, 14, 7, BLUE[1]) + path("M36 11 C43 14 43 21 38 26", STROKE, 2.4) + poly([(34, 24), (41, 24.5), (36.5, 31)], STROKE)


@icon("elec_gate_swap")
def _():
    gate = lambda x, y, c: poly([(x, y), (x + 13, y + 7), (x, y + 14)], c)
    return gate(8, 6, GREY[1]) + gate(8, 28, BLUE[1]) + path("M29 13 C40 14 40 34 29 35", STROKE, 2.4) + poly([(32, 9), (25, 13), (32, 17)], STROKE) + poly([(32, 31), (25, 35), (32, 39)], STROKE)


@icon("elec_pin_swap")
def _():
    pin = lambda y, c: line(6, y, 19, y, c, 2.8) + circle(7, y, 2.6, c)
    return rect(19, 7, 23, 34, E_CHIP[1], 2, 'stroke="%s" stroke-width="2"' % STROKE) + pin(16, GREY[0]) + pin(32, BLUE[1]) + path("M28 16 C37 18 37 30 28 32", WHITE, 2.4) + poly([(30, 11.5), (23.5, 16), (30, 20.5)], WHITE) + poly([(30, 27.5), (23.5, 32), (30, 36.5)], WHITE)


@icon("elec_align")
def _():
    return line(9, 5, 9, 43, BLUE[1], 2.6) + rect(12, 9, 16, 9, GREY[1], 1) + rect(12, 21, 29, 9, GREY[0], 1) + rect(12, 33, 21, 9, GREY[1], 1)


@icon("elec_renumber")
def _():
    box = lambda x, y, c: rect(x, y, 13, 10, c, 2)
    return box(5, 7, GREY[1]) + box(5, 19, GREY[1]) + box(5, 31, GREY[1]) + "".join(
        path("M%s" % d, BLUE[1], 2.8) for d in ("28 9 L31 7 L31 17", "27 21 C28 18 34 18 33 22 L27 28 L34 28", "27 32 C32 29 35 34 30 35.5 C35 36 33 42 27 40")
    )


@icon("elec_info")
def _():
    return _es_chip(10, 9, 16, 24) + circle(34, 33, 9.5, BLUE[1]) + circle(34, 28.4, 1.7, WHITE) + line(34, 32, 34, 38, WHITE, 2.8)


@icon("elec_find")
def _():
    return _e_resistor(12, 13, 14, 7) + path("M24.5 25 a7.5 7.5 0 1 0 0.01 0", BLUE[1], 3) + line(30, 38, 37, 44, BLUE[1], 4)


@icon("elec_net_breakout")
def _():
    return rect(5, 8, 13, 32, E_CHIP[1], 2, 'stroke="%s" stroke-width="2"' % STROKE) + "".join(line(18, y, 27, y, BLUE[1], 2.2) + _es_tag(27, y) for y in (14, 24, 34))


@icon("elec_bus_breakout")
def _():
    return line(10, 5, 10, 43, BLUE[2], 5) + "".join(line(10, y, 17, y + 6, BLUE[1], 2.2) + line(17, y + 6, 27, y + 6, BLUE[1], 2.2) + _es_tag(27, y + 6) for y in (6, 17, 28))


@icon("elec_grid")
def _():
    dots = "".join(circle(x, y, 1.7, GREY[2]) for x in (8, 18, 28, 38) for y in (8, 18, 28, 38))
    return dots + line(8, 28, 28, 28, BLUE[1], 2.6) + line(28, 28, 28, 8, BLUE[1], 2.6) + circle(28, 28, 3.4, BLUE[1])


def _es_wave(x, y, w, h, color, width=2.8):
    return path("M%.1f %.1f C%.1f %.1f %.1f %.1f %.1f %.1f C%.1f %.1f %.1f %.1f %.1f %.1f" % (
        x, y, x + w * 0.18, y - h, x + w * 0.32, y - h, x + w / 2, y, x + w * 0.68, y + h, x + w * 0.82, y + h, x + w, y), color, width)


@icon("elec_simulate")
def _():
    return rect(5, 8, 38, 30, DARK, 3, 'stroke="%s" stroke-width="2"' % GREY[2]) + line(10, 23, 38, 23, GREY[2], 1.2) + _es_wave(10, 23, 28, 13, BLUE[1], 3)


@icon("elec_probe_v")
def _():
    return line(5, 38, 43, 38, "#4fc27a", 2.6) + line(18, 37, 29, 22, STROKE, 2.4) + line(28, 24, 39, 8, BLUE[1], 6) + circle(18, 38, 3, STROKE) + path("M7 9 L12 22 L17 9", BLUE[1], 2.8)


@icon("elec_probe_phase")
def _():
    return line(5, 38, 43, 38, "#4fc27a", 2.6) + line(18, 37, 29, 22, STROKE, 2.4) + line(28, 24, 39, 8, BLUE[1], 6) + circle(18, 38, 3, STROKE) + path("M12.5 9 a6 6 0 1 0 0.01 0", BLUE[1], 2.4) + line(12.5, 6, 12.5, 24, BLUE[1], 2.4)


@icon("elec_source")
def _():
    return line(24, 3, 24, 11) + line(24, 37, 24, 45) + path("M24 11 a13 13 0 1 0 0.01 0", STROKE, 2.4) + _es_wave(16, 24, 16, 8, BLUE[1], 2.8)


@icon("elec_model")
def _():
    return _es_chip(9, 8, 20, 24) + _es_wave(12, 20, 14, 7, BLUE[1], 2.4) + plus_badge(37, 36)


@icon("elec_optimize")
def _():
    return path("M5 12 L16 12 L16 20 L28 20 L28 12 L43 12", GREY[2], 2.2) + path("M5 34 L43 34", "#4fc27a", 3.2) + circle(5, 34, 2.6, STROKE) + circle(43, 34, 2.6, STROKE) + path("M24 23 L24 30 M20.5 26.5 L24 30 L27.5 26.5", BLUE[1], 2.4)


@icon("elec_script")
def _():
    return path("M10 4 L30 4 L39 13 L39 44 L10 44 Z", STROKE, 2.4) + path("M17 17 L23 22 L17 27", "#4fc27a", 3) + line(25, 28, 33, 28, "#4fc27a", 3) + line(16, 36, 32, 36, GREY[2], 2)
