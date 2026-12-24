# SPDX-License-Identifier: LGPL-2.1-or-later
# The 2D PCB tab's own icons (ribbon_config.py ELEC_PCB_*). Run inside make_icons.py's namespace after icons_electronics.py,
# whose board, pads and traces (_e_board, _e_pad, _e_trace) they share. Original artwork.
# flake8: noqa


def _p_part(x, y, w=16, h=9, color=None):
    """A small chip from above: its body and two feet at each end."""
    feet = "".join(rect(a, y + 1.5, 3, h - 3, E_CU) for a in (x - 3, x + w))
    return feet + rect(x, y, w, h, color or E_CHIP[0], 1, 'stroke="%s" stroke-width="1.2"' % GREY[2])


def _p_cross(x, y, r=5):
    return line(x - r, y - r, x + r, y + r, RED, 3) + line(x + r, y - r, x - r, y + r, RED, 3)


def _p_lock(x, y, k=1.0):
    return path("M%.1f %.1f v%.1f a%.1f %.1f 0 0 1 %.1f 0 v%.1f" % (x - 4 * k, y, -4 * k, 4 * k, 4 * k, 8 * k, 4 * k), WHITE, 2.4 * k) + rect(x - 6.5 * k, y, 13 * k, 10 * k, GOLD[0], 1.5)


@icon("elec_update")
def _():
    return rect(4, 6, 19, 17, DARK, 1.5, 'stroke="%s" stroke-width="1.6"' % GREY[2]) + _e_resistor(10, 14.5, 7, 5) + rect(21, 24, 23, 18, E_BOARD[1], 2, 'stroke="%s" stroke-width="1.4"' % E_BOARD[0]) + _e_pad(27, 33, 3, 1.2) + _e_pad(38, 33, 3, 1.2) + path("M28 11 L36 11 L36 16", BLUE[1], 2.8) + poly([(30.5, 15), (41.5, 15), (36, 22)], BLUE[1])


@icon("elec_lock")
def _():
    return _e_board(4, 7, 34, 26) + _p_part(12, 15, 18, 10) + _p_lock(36, 30)


@icon("elec_lock_all")
def _():
    return _e_board(4, 7, 34, 26) + _p_part(9, 11, 9, 7) + _p_part(24, 11, 9, 7) + _p_part(9, 22, 9, 7) + _p_lock(36, 30)


@icon("elec_stitch")
def _():
    return poly([(5, 9), (43, 9), (43, 39), (5, 39)], E_CU) + "".join(circle(x, y, 3.8, BLUE[2]) + circle(x, y, 1.7, DARK) for y in (16, 24, 32) for x in (12, 24, 36))


@icon("elec_ripup_net")
def _():
    return _e_board() + _e_trace([(12, 16), (24, 16), (24, 32), (36, 32)], 2.6) + _e_trace([(24, 24), (36, 24)], 2.6) + _e_pad(12, 16) + _e_pad(36, 32) + _e_pad(36, 24, 3) + _p_cross(16, 31)


@icon("elec_ripup_path")
def _():
    return _p_part(3, 31, 11, 9) + _p_part(34, 8, 11, 9) + path("M17 35 L24 35 L24 12 L31 12", E_CU, 2.4, "none") + _p_cross(24, 24, 6)


@icon("elec_ripup_all")
def _():
    return _e_board() + "".join(_e_trace([(11, y), (20, y)], 2.4) + _e_trace([(30, y), (37, y)], 2.4) for y in (15, 24, 33)) + line(18, 16, 31, 32, RED, 3.6) + line(31, 16, 18, 32, RED, 3.6)


@icon("elec_pour_outline")
def _():
    return _e_board() + rect(8.5, 12.5, 31, 23, E_CU, 1.5) + circle(19, 24, 6, E_BOARD[1]) + _e_pad(19, 24, 3.4, 1.4) + rect(5, 9, 38, 30, "none", 3, 'stroke="%s" stroke-width="2.4"' % BLUE[1])


@icon("elec_keepout")
def _():
    return poly([(5, 9), (43, 9), (43, 39), (5, 39)], E_CU) + rect(14, 15, 20, 18, DARK, 1, 'stroke="%s" stroke-width="2.4"' % BLUE[1]) + circle(24, 24, 5.6, "none", RED, 2.4) + line(20, 28, 28, 20, RED, 2.4)


def _p_align(bars, line_at, down):
    """Two chips against a line: `bars` (x, y, w, h)."""
    out = "".join(rect(x, y, w, h, c, 1, 'stroke="%s" stroke-width="1.2"' % GREY[2]) for (x, y, w, h), c in zip(bars, (E_CHIP[0], E_BOARD[0])))
    return out + (line(line_at, 5, line_at, 43, BLUE[1], 2.8) if down else line(5, line_at, 43, line_at, BLUE[1], 2.8))


@icon("elec_align_left")
def _():
    return _p_align([(10, 10, 28, 11), (10, 27, 17, 11)], 8, True)


@icon("elec_align_right")
def _():
    return _p_align([(10, 10, 28, 11), (21, 27, 17, 11)], 40, True)


@icon("elec_align_top")
def _():
    return _p_align([(10, 10, 11, 28), (27, 10, 11, 17)], 8, False)


@icon("elec_align_bottom")
def _():
    return _p_align([(10, 10, 11, 28), (27, 21, 11, 17)], 40, False)


@icon("elec_align_column")
def _():
    return _p_align([(10, 10, 28, 11), (15, 27, 18, 11)], 24, True)


@icon("elec_align_row")
def _():
    return _p_align([(10, 10, 11, 28), (27, 15, 11, 18)], 24, False)


@icon("elec_spread_x")
def _():
    return "".join(rect(x, 13, 8, 18, E_CHIP[0], 1, 'stroke="%s" stroke-width="1.2"' % GREY[2]) for x in (5, 20, 35)) + "".join(line(x, 38, x + 11, 38, BLUE[1], 2.6) + line(x, 34, x, 42, BLUE[1], 2.6) + line(x + 11, 34, x + 11, 42, BLUE[1], 2.6) for x in (11, 26))


@icon("elec_spread_y")
def _():
    return "".join(rect(13, y, 18, 8, E_CHIP[0], 1, 'stroke="%s" stroke-width="1.2"' % GREY[2]) for y in (5, 20, 35)) + "".join(line(38, y, 38, y + 11, BLUE[1], 2.6) + line(34, y, 42, y, BLUE[1], 2.6) + line(34, y + 11, 42, y + 11, BLUE[1], 2.6) for y in (11, 26))


@icon("elec_array")
def _():
    return _e_board() + "".join(_p_part(x, y, 9, 6, BLUE[2] if (x, y) != (10, 14) else None) for x in (10, 27) for y in (14, 28))


@icon("elec_split")
def _():
    return _e_trace([(5, 34), (18, 34), (27, 16), (43, 16)], 4.2) + circle(18, 34, 4.4, BLUE[1], WHITE, 1.4) + circle(27, 16, 4.4, BLUE[1], WHITE, 1.4)


@icon("elec_polygon")
def _():
    return poly([(9, 14), (27, 8), (41, 21), (34, 39), (13, 36)], "none", 'stroke="%s" stroke-width="2.8"' % WHITE) + "".join(pt(x, y) for x, y in ((9, 14), (27, 8), (41, 21), (34, 39), (13, 36)))


@icon("elec_measure")
def _():
    return _e_board(5, 6, 38, 21) + _e_pad(13, 16, 4) + _e_pad(35, 16, 4) + line(13, 22, 13, 42, STROKE, 1.4) + line(35, 22, 35, 42, STROKE, 1.4) + line(16, 37, 32, 37, BLUE[1], 2.4) + poly([(13, 37), (19, 33.5), (19, 40.5)], BLUE[1]) + poly([(35, 37), (29, 33.5), (29, 40.5)], BLUE[1])


@icon("elec_classes")
def _():
    return "".join(_e_trace([(5, y), (30, y)], w, c) for y, w, c in ((12, 6.5, E_CU), (24, 4, BLUE[2]), (36, 2.2, GREEN))) + "".join(rect(34, y - 4, 9, 8, c, 1.5) for y, c in ((12, E_CU), (24, BLUE[2]), (36, GREEN)))


@icon("elec_show")
def _():
    return _e_board(4, 7, 36, 28) + _e_trace([(10, 28), (18, 28), (26, 17), (34, 17)], 2.6, WARN) + _e_pad(10, 28, 3) + circle(28, 26, 9, "none", WHITE, 2.8) + line(34.5, 32.5, 42, 41, WHITE, 4)


@icon("elec_layers")
def _():
    out = ""
    for y, c in ((33, BLUE[2]), (24, E_CU)):
        out += poly([(20, y - 8), (36, y), (20, y + 8), (4, y)], c, 'stroke="%s" stroke-width="1.2"' % DARK)
    return out + path("M22 13 Q32 2 42 13 Q32 24 22 13 Z", WHITE, 2, DARK) + circle(32, 13, 3.6, BLUE[1])


@icon("elec_below")
def _():
    return poly([(5, 14), (24, 6), (43, 14), (24, 22)], E_BOARD[1], 'stroke="%s" stroke-width="1.4"' % E_BOARD[0]) + _e_trace([(16, 13.5), (24, 13.5), (31, 15)], 2) + path("M12 38 Q24 26 36 38 Q24 48 12 38 Z", WHITE, 2, DARK) + circle(24, 38, 3.6, BLUE[1]) + line(24, 31, 24, 26, BLUE[1], 2.6) + poly([(19.5, 27), (28.5, 27), (24, 21.5)], BLUE[1])


def _p_flash(x, y, k=1.0):
    return poly([(x + a * k, y + b * k) for a, b in ((2, -12), (-6, 2), (0, 2), (-3, 12), (8, -3), (2, -3), (6, -12))], WHITE, 'stroke="%s" stroke-width="1"' % DARK)


@icon("elec_quick_wire")
def _():
    return _e_board() + _e_trace([(12, 32), (19, 32), (34, 17)], 3) + _e_pad(12, 32, 4) + _e_pad(35, 16, 4) + _p_flash(34, 31)


@icon("elec_quick_net")
def _():
    return _e_board() + _e_trace([(12, 15), (12, 32), (27, 32)], 3) + _e_trace([(12, 15), (35, 15)], 3) + _e_pad(12, 15, 3.6) + _e_pad(12, 32, 3.6) + _e_pad(27, 32, 3.6) + _e_pad(35, 15, 3.6) + _p_flash(35, 29)


@icon("elec_quick_many")
def _():
    return _e_board() + "".join(_e_trace([(11, y), (17, y), (22, y + 4), (36, y + 4)], 2.6, c) + _e_pad(11, y, 3) + _e_pad(36, y + 4, 3) for y, c in ((13, E_CU), (21, BLUE[1]), (29, E_CU))) + _p_flash(30, 32, 0.8)


@icon("elec_slice")
def _():
    return "".join(_e_trace([(5, y), (20, y)], 4) + _e_trace([(28, y), (43, y)], 4) for y in (15, 24, 33)) + path("M28 5 L20 43", WHITE, 2.4) + circle(28, 5, 2.6, BLUE[1]) + circle(20, 43, 2.6, BLUE[1])


@icon("elec_miter")
def _():
    return _e_trace([(6, 12), (36, 12), (36, 42)], 3, GREY[2]) + _e_trace([(6, 12), (22, 12), (36, 26), (36, 42)], 4.4) + circle(22, 12, 3.6, BLUE[1], WHITE, 1.4) + circle(36, 26, 3.6, BLUE[1], WHITE, 1.4)


def _p_fan(chip):
    out = _e_board()
    for y in (15, 24, 33):
        out += _e_trace([(chip, y), (chip + 14, y - 3)], 2.2) + _e_pad(chip + 14, y - 3, 3.2)
    return out


@icon("elec_fanout")
def _():
    return _p_fan(21) + rect(9, 10, 11, 28, E_CHIP[0], 1, 'stroke="%s" stroke-width="1.2"' % GREY[2]) + "".join(rect(19, y - 2, 4, 4, E_CU) for y in (15, 24, 33))


@icon("elec_fanout_net")
def _():
    return _p_fan(17) + "".join(rect(10, y - 3, 8, 6, WARN, 1) for y in (15, 24, 33))


@icon("elec_pair")
def _():
    return _e_board() + "".join(_e_trace([(11, 16 + d), (17, 16 + d), (29, 28 + d), (37, 28 + d)], 2.8, c) + _e_pad(11, 16 + d, 3) + _e_pad(37, 28 + d, 3) for d, c in ((-2, E_CU), (6, BLUE[1])))


@icon("elec_multiple")
def _():
    return _e_board() + "".join(_e_trace([(10, 13 + d), (16, 13 + d), (28, 21 + d), (38, 21 + d)], 2.2) + _e_pad(10, 13 + d, 2.2) for d in (0, 5.5, 11, 16.5))


@icon("elec_dimension")
def _():
    return (_e_board() + line(12, 14, 12, 30, WHITE, 1.4) + line(36, 14, 36, 30, WHITE, 1.4) + line(12, 18, 36, 18, BLUE[1], 2)
            + path("M17 14.5L12.5 18L17 21.5", BLUE[1], 2) + path("M31 14.5L35.5 18L31 21.5", BLUE[1], 2)
            + _e_pad(12, 33, 3.4) + _e_pad(36, 33, 3.4))
