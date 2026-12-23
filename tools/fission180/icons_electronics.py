# SPDX-License-Identifier: LGPL-2.1-or-later
# ELECTRONICS workspace icons: the workspace, its editors and their commands (ribbon_config.py ELEC_*). Run inside
# make_icons.py's namespace (poly, circle, line, ... are its helpers). Original artwork in the style of the existing
# icons: a board is green with gold copper, a schematic is thin light lines, what the tool makes is blue.
# flake8: noqa

E_BOARD = ("#3f9e63", "#2f7d4d", "#24613b")  # top, left, right
E_CU = GOLD[1]
E_CHIP = ("#5a6270", "#434a56", "#333944")


def _e_board(x=5, y=9, w=38, h=30):
    return rect(x, y, w, h, E_BOARD[1], 3, 'stroke="%s" stroke-width="1.4"' % E_BOARD[0])


def _e_pad(x, y, r=3.4, hole=1.5):
    return circle(x, y, r, E_CU) + (circle(x, y, hole, DARK) if hole else "")


def _e_trace(points, w=2.6, color=E_CU):
    return path("M" + " L".join("%.1f %.1f" % p for p in points), color, w)


def _e_resistor(x, y, w=16, h=8, color=STROKE):
    return line(x - 6, y, x, y, color) + rect(x, y - h / 2, w, h, "none", 0, 'stroke="%s" stroke-width="2"' % color) + line(x + w, y, x + w + 6, y, color)


def _e_sheet():
    return rect(5, 7, 38, 34, DARK, 2, 'stroke="%s" stroke-width="1.6"' % GREY[2])


@icon("workspace_electronics")
def _():
    legs = "".join(line(8, y, 14, y, E_CU, 2.4) + line(34, y, 40, y, E_CU, 2.4) for y in (15, 21, 27, 33))
    return legs + rect(13, 9, 22, 30, E_CHIP[0], 2, 'stroke="%s" stroke-width="1.4"' % GREY[2]) + circle(18, 14, 2, WHITE)


@icon("elec_new")
def _():
    return _e_board() + _e_trace([(12, 17), (20, 17), (27, 24), (27, 30)]) + _e_pad(12, 17) + _e_pad(27, 30) + plus_badge(37, 36)


def _e_file():
    return _e_board() + _e_trace([(12, 17), (20, 17), (27, 24), (27, 30)]) + _e_pad(12, 17) + _e_pad(27, 30)


@icon("elec_import")
def _():
    return _e_file() + arrow(46, 38, 27, 38, WHITE, 3, 7)


@icon("elec_export_kicad")
def _():
    return _e_file() + arrow(27, 38, 46, 38, WHITE, 3, 7)


@icon("elec_schematic")
def _():
    return _e_sheet() + _e_resistor(17, 17, 14, 7) + line(11, 17, 11, 31) + line(37, 17, 37, 31) + line(11, 31, 20, 31) + line(28, 31, 37, 31) + poly([(20, 26), (28, 31), (20, 36)], BLUE[1]) + line(28.5, 26, 28.5, 36, BLUE[1], 2.2)


@icon("elec_pcb")
def _():
    return _e_board() + _e_trace([(12, 16), (20, 16), (28, 24), (36, 24)]) + _e_trace([(12, 32), (24, 32), (30, 32)], 2.6, BLUE[2]) + _e_pad(12, 16) + _e_pad(36, 24) + _e_pad(12, 32) + _e_pad(31, 32)


@icon("elec_pcb3d")
def _():
    return block(-15, -11, 0, 30, 22, 3, E_BOARD) + block(-9, -6, 3, 11, 9, 5, E_CHIP) + block(6, -6, 3, 6, 12, 8, BLUE)


@icon("elec_library")
def _():
    return "".join(rect(x, 9, 8, 31, c, 1) + rect(x + 1.5, 14, 5, 2, WHITE) for x, c in ((6, BLUE[2]), (15, E_BOARD[0]), (24, E_CU))) + poly([(33, 12), (40, 10), (46, 38), (39, 40)], GREY[2])


@icon("elec_place")
def _():
    return rect(12, 13, 20, 18, E_CHIP[0], 1.5, 'stroke="%s" stroke-width="1.4"' % GREY[2]) + "".join(line(x, 8, x, 13, E_CU, 2.4) + line(x, 31, x, 36, E_CU, 2.4) for x in (16, 22, 28)) + plus_badge(37, 36)


@icon("elec_net")
def _():
    return _e_trace([(7, 12), (24, 12), (24, 34), (41, 34)], 2.8, GREEN) + pt(7, 12) + pt(41, 34)


@icon("elec_name")
def _():
    return line(5, 36, 43, 36, GREEN, 2.8) + path("M14 28 L14 10 L30 28 L30 10", BLUE[1], 3.2)


@icon("elec_label")
def _():
    return line(5, 36, 24, 36, GREEN, 2.8) + line(24, 36, 24, 26, GREEN, 2.0) + poly([(10, 10), (36, 10), (43, 18), (36, 26), (10, 26)], BLUE[2]) + line(16, 18, 32, 18, WHITE, 2.6)


@icon("elec_junction")
def _():
    return line(6, 24, 42, 24, GREEN, 2.8) + line(24, 6, 24, 42, GREEN, 2.8) + circle(24, 24, 6, BLUE[1])


@icon("elec_no_connect")
def _():
    return line(5, 24, 27, 24, STROKE, 2.6) + line(21, 14, 41, 34, RED, 3.4) + line(41, 14, 21, 34, RED, 3.4)


@icon("elec_bus")
def _():
    return line(12, 6, 12, 42, BLUE[2], 5.5) + "".join(path("M12 %d L18 %d L42 %d" % (y, y + 6, y + 6), GREEN, 2.4) for y in (6, 17, 28))


@icon("elec_rotate")
def _():
    return rect(15, 20, 18, 14, E_CHIP[0], 1, 'stroke="%s" stroke-width="1.4"' % GREY[2]) + path("M8 24 A17 17 0 0 1 38 16", BLUE[1], 2.8) + poly([(41, 21), (32, 17), (40, 10)], BLUE[1])


@icon("elec_value")
def _():
    return _e_resistor(12, 14, 24, 10) + path("M9 32 L15 32 L15 41 M9 41 L21 41 M9 35 L15 32", BLUE[1], 2.6) + path("M27 41 L27 30 M27 36 L34 30 M27 36 L35 41", BLUE[1], 2.6)


@icon("elec_erc")
def _():
    return _e_sheet() + _e_trace([(10, 16), (22, 16), (22, 26)], 2.2, STROKE) + path("M17 28 L24 35 L38 16", GREEN, 4.2)


@icon("elec_errors")
def _():
    return "".join(line(18, y, 42, y, GREY[1], 2.6) for y in (12, 24, 36)) + circle(9, 12, 4, RED) + circle(9, 24, 4, WARN) + circle(9, 36, 4, GREEN)


@icon("elec_board_shape")
def _():
    return path("M7 10 L30 10 A11 11 0 0 1 41 21 L41 38 L20 38 L20 30 L7 30 Z", BLUE[1], 2.8, E_BOARD[1]) + pt(7, 10) + pt(41, 38) + pt(7, 30)


@icon("elec_hole")
def _():
    return _e_board() + circle(24, 24, 9.5, DARK, BLUE[1], 2.6) + line(24, 19, 24, 29, STROKE, 1.4) + line(19, 24, 29, 24, STROKE, 1.4)


@icon("elec_route")
def _():
    return _e_board() + _e_trace([(12, 32), (20, 32), (30, 22)], 3.4) + _e_pad(12, 32, 4.2) + line(30, 22, 37, 15, WHITE, 1.4, 'stroke-dasharray="2.4 2.4"') + circle(30, 22, 2.6, BLUE[0]) + _e_pad(37, 15, 4.2)


@icon("elec_via")
def _():
    return _e_trace([(4, 17), (24, 24)], 4.2) + _e_trace([(24, 24), (44, 31)], 4.2, BLUE[2]) + circle(24, 24, 10, E_CU) + circle(24, 24, 4.8, DARK)


@icon("elec_ratsnest")
def _():
    return _e_board() + "".join(line(a, b, c, d, E_CU, 1.6) for a, b, c, d in ((12, 15, 36, 32), (12, 32, 34, 16), (12, 32, 24, 34))) + "".join(_e_pad(x, y, 3, 1.2) for x, y in ((12, 15), (36, 32), (12, 32), (34, 16), (24, 34)))


@icon("elec_autorouter")
def _():
    return _e_board() + _e_trace([(11, 15), (22, 15), (37, 30)], 2.2) + _e_trace([(11, 21), (19, 21), (30, 32)], 2.2) + _e_trace([(11, 27), (16, 27), (21, 32)], 2.2) + poly([(31, 5), (24, 18), (31, 18), (27, 29), (41, 13), (33, 13), (38, 5)], WHITE, 'stroke="%s" stroke-width="1"' % DARK)


@icon("elec_ripup")
def _():
    return _e_board() + _e_trace([(12, 31), (19, 31)], 3.2) + _e_trace([(30, 17), (36, 17)], 3.2) + line(20, 30, 29, 18, STROKE, 1.4, 'stroke-dasharray="2.2 2.6"') + _e_pad(12, 31) + _e_pad(36, 17) + line(20, 19, 29, 28, RED, 3) + line(29, 19, 20, 28, RED, 3)


@icon("elec_pour")
def _():
    return _e_board() + poly([(9, 13), (39, 13), (39, 35), (24, 35), (18, 29), (9, 29)], E_CU) + circle(29, 23, 6.6, E_BOARD[1]) + _e_pad(29, 23, 3.8, 1.6) + line(29, 16, 29, 20, E_CU, 2) + line(29, 26, 29, 30, E_CU, 2)


@icon("elec_flip")
def _():
    return poly([(6, 12), (20, 8), (20, 36), (6, 40)], E_BOARD[0]) + poly([(28, 8), (42, 12), (42, 40), (28, 36)], BLUE[2]) + path("M16 5 A12 6 0 0 1 32 5", WHITE, 2.2) + line(24, 6, 24, 42, STROKE, 1.4, 'stroke-dasharray="3 2.6"')


@icon("elec_rules")
def _():
    return _e_trace([(6, 14), (42, 14)], 5.5) + _e_trace([(6, 34), (42, 34)], 5.5) + arrow(24, 24, 24, 17.5, WHITE, 2, 5) + arrow(24, 24, 24, 30.5, WHITE, 2, 5)


@icon("elec_stack")
def _():
    out = ""
    for y, c in ((34, BLUE[2]), (26, E_BOARD[0]), (18, E_CU)):
        out += poly([(24, y - 9), (43, y), (24, y + 9), (5, y)], c, 'stroke="%s" stroke-width="1.2"' % DARK)
    return out


@icon("elec_gerber")
def _():
    return _e_board(4, 6, 32, 25) + _e_trace([(10, 13), (18, 13), (26, 21)]) + _e_pad(10, 13, 3) + _e_pad(27, 22, 3) + arrow(25, 40, 44, 40, GREEN, 3.0, 6.0) + line(25, 33, 25, 40, GREEN, 3)


@icon("elec_cam_preview")
def _():
    return _e_board(4, 6, 32, 25) + _e_trace([(10, 13), (18, 13), (26, 21)]) + _e_pad(10, 13, 3) + circle(29, 28, 10.5, DARK, WHITE, 2.4) + _e_pad(29, 28, 5, 2.2) + line(37, 36, 43.5, 42.5, WHITE, 4)


@icon("elec_bom")
def _():
    out = _e_sheet()
    for y in (15, 24, 33):
        out += rect(11, y - 2.8, 6, 5.6, E_CU if y == 15 else E_CHIP[0], 1) + line(21, y, 37, y, WHITE, 2.4)
    return out


@icon("elec_positions")
def _():
    return _e_board(5, 17, 38, 26) + rect(17, 24, 14, 12, E_CHIP[1], 1.5, 'stroke="%s" stroke-width="1.6"' % WHITE) + arrow(24, 3, 24, 22, BLUE[1], 3, 6) + line(10, 30, 14, 30, E_CU, 2.4) + line(34, 30, 38, 30, E_CU, 2.4)


@icon("elec_symbol")
def _():
    return poly([(13, 8), (36, 24), (13, 40)], DARK, 'stroke="%s" stroke-width="2.2"' % STROKE) + line(4, 17, 13, 17) + line(4, 31, 13, 31) + line(36, 24, 45, 24) + line(17, 17, 22, 17, BLUE[1]) + line(17, 31, 22, 31, BLUE[1]) + line(19.5, 28.5, 19.5, 33.5, BLUE[1])


@icon("elec_footprint")
def _():
    return "".join(rect(x, y, 5, 9, E_CU) for x in (10, 21.5, 33) for y in (7, 32)) + rect(9, 19, 30, 10, "none", 0, 'stroke="%s" stroke-width="2"' % WHITE) + circle(13.5, 24, 1.7, WHITE)


@icon("elec_package")
def _():
    legs = "".join(block(x, 9, 0, 3, 5, 2, GOLD) for x in (-11, -3, 5))
    return block(-13, -9, 1, 24, 18, 9, E_CHIP) + legs


@icon("elec_pin")
def _():
    return line(8, 24, 30, 24, STROKE, 2.8) + circle(8, 24, 4, "none", GREEN, 2.4) + line(30, 9, 30, 39, STROKE, 2.4) + path("M16 17 L19 14 L19 21", BLUE[1], 2.2) + line(35, 24, 42, 24, BLUE[1], 2.4)


@icon("elec_pad_smd")
def _():
    return rect(9, 13, 30, 22, E_CU, 4) + rect(6, 10, 36, 28, "none", 5, 'stroke="%s" stroke-width="1.6" stroke-dasharray="3 2.6"' % GREEN)


@icon("elec_pad_pth")
def _():
    return circle(24, 24, 15, E_CU) + circle(24, 24, 7, DARK)


@icon("elec_connect")
def _():
    return poly([(6, 12), (20, 20), (6, 28)], DARK, 'stroke="%s" stroke-width="2"' % STROKE) + rect(32, 10, 9, 7, E_CU) + rect(32, 24, 9, 7, E_CU) + path("M20 20 L26 20 L26 13.5 L32 13.5", BLUE[1], 2.4) + path("M10 34 L10 40 L36 40 L36 31", BLUE[1], 2.4)


@icon("elec_settings")
def _():
    return block(-15, -11, 0, 30, 22, 3, E_BOARD) + circle(35, 35, 8.5, GREY[1]) + "".join(line(35 + 7 * math.cos(a * math.pi / 4), 35 + 7 * math.sin(a * math.pi / 4), 35 + 11 * math.cos(a * math.pi / 4), 35 + 11 * math.sin(a * math.pi / 4), GREY[1], 3.4) for a in range(8)) + circle(35, 35, 3.4, DARK)


@icon("elec_push2d")
def _():
    return block(-12, -8, 0, 22, 15, 3, E_BOARD, 22, 18, 0.9) + arrow(24, 26, 24, 34, GREEN, 3, 6) + rect(9, 36, 30, 9, E_BOARD[1], 1.5, 'stroke="%s" stroke-width="1.2"' % E_BOARD[0]) + _e_trace([(14, 40.5), (32, 40.5)], 2.2)


@icon("elec_outline_link")
def _():
    return rect(5, 5, 26, 20, "none", 2, 'stroke="%s" stroke-width="2.4"' % BLUE[1]) + rect(17, 21, 26, 21, E_BOARD[1], 2, 'stroke="%s" stroke-width="1.6"' % E_BOARD[0]) + _e_trace([(22, 31), (37, 31)], 2.4) + pt(5, 5) + pt(31, 5)


@icon("elec_part_move")
def _():
    return block(-15, -11, 0, 30, 22, 3, E_BOARD) + block(-5, -4, 3, 9, 7, 6, E_CHIP) + arrow(24, 12, 40, 21, BLUE[1], 2.8, 6) + arrow(24, 12, 8, 21, BLUE[1], 2.8, 6)


@icon("elec_part_flip")
def _():
    return block(-15, -11, 0, 30, 22, 3, E_BOARD) + block(-5, -4, 3, 9, 7, 6, E_CHIP) + path("M38 12 A9 13 0 0 1 38 38", BLUE[1], 2.8) + poly([(34, 41), (42, 41), (37, 33)], BLUE[1])


@icon("elec_enclosure")
def _():
    return block(-15, -12, 0, 30, 24, 11, GREY) + block(-15, -12, 16, 30, 24, 3, BLUE) + rect(12, 31, 8, 5, DARK, 1)
