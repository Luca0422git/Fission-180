# SPDX-License-Identifier: LGPL-2.1-or-later
# FORM tab (form_ui.py): the clay tools. Run by make_icons.py in its own namespace (@icon, poly,
# line, path, arrow, the palette...). Original artwork: a soft sheet of clay cut into four-cornered
# faces, seen from above at a slant; the faces a tool works on are blue, its edges and points orange.
# flake8: noqa
_fmEDGE = "#5d6875"


def _fm_at(u, v, h=0.0, s=1.0, ox=24, oy=15):
    """A place on the sheet: u to the right, v to the front, h up."""
    return (ox + (u - v) * 7.0 * s, oy + (u + v) * 4.0 * s - h * s)


def _fm_clay(n=3, m=3, up=lambda u, v: 0.0, hot=(), gone=(), edges=(), points=(), s=1.0, ox=24, oy=15,
          place=None):  # fmt: skip
    at = place or (lambda u, v: _fm_at(u, v, up(u, v), s, ox, oy))
    out = ""
    for v in range(m):
        for u in range(n):
            if (u, v) in gone:
                continue
            four = [at(u, v), at(u + 1, v), at(u + 1, v + 1), at(u, v + 1)]
            shade = BLUE[(u + v) % 2] if (u, v) in hot else GREY[(u + v) % 2]
            out += poly(four, shade, 'stroke="%s" stroke-width="0.9" stroke-linejoin="round"' % _fmEDGE)
    for a, b in edges:
        out += line(*at(*a), *at(*b), ORANGE, 2.8)
    for p in points:
        x, y = at(*p)
        out += circle(x, y, 2.6, ORANGE)
    return out


def _fm_hill(top=9.0, u0=1.5, v0=1.5, wide=1.6):
    return lambda u, v: top * math.exp(-((u - u0) ** 2 + (v - v0) ** 2) / wide)


def _fm_soft(d, lines, fill=GREY[0]):
    """A soft body: its outline and the lines on it."""
    out = path(d, _fmEDGE, 1.4, fill)
    for one in lines:
        out += path(one, _fmEDGE, 1.0)
    return out


_fm_CUBE = "M10 16 Q10 13 13 12 L23 8 Q25 7 27 8 L36 12 Q39 13 39 16 V31 Q39 34 36 35 L27 40 Q24.5 41 22 40 L13 35 Q10 34 10 31 Z"
_fm_CUBE_LINES = ("M10.5 14.5 Q16 18 24.5 21 Q33 18 38.5 14.5", "M24.5 21 V40.5", "M10 23.5 Q17 28 24.5 30.5 Q32 28 39 23.5",
               "M17.5 18.5 V37.5", "M31.5 18.5 V37.5", "M18 10 Q25 14 31.5 18", "M31 10 Q24 14 17.5 18")  # fmt: skip


def _fm_mirror_line():
    return line(24, 5, 24, 43, GREEN, 2.0, 'stroke-dasharray="4 3"')


@icon("form_create")
def _():
    return _fm_soft(_fm_CUBE, _fm_CUBE_LINES, PURPLE[1]) + plus_badge(38, 38, 7.5)


@icon("form_box")
def _():
    return _fm_soft(_fm_CUBE, _fm_CUBE_LINES, BLUE[1])


@icon("form_plane")
def _():
    return _fm_clay(hot=[(u, v) for u in range(3) for v in range(3)])


@icon("form_cylinder")
def _():
    out = path("M11 12 V36 Q11 42 24 42 Q37 42 37 36 V12", _fmEDGE, 1.4, BLUE[1])
    for x, y in ((17, 40.5), (24, 42), (31, 40.5)):
        out += line(x, y - 23.5, x, y, _fmEDGE, 1.0)
    out += path("M11 24 Q11 30 24 30 Q37 30 37 24", _fmEDGE, 1.0)
    return out + ellipse(24, 12, 13, 6, DBLUE[2], _fmEDGE, 1.4)


@icon("form_sphere")
def _():
    out = circle(24, 24, 17, BLUE[1], _fmEDGE, 1.4)
    out += ellipse(24, 24, 8, 17, "none", _fmEDGE, 1.0) + line(24, 7, 24, 41, _fmEDGE, 1.0)
    for y, r in ((16, 15), (24, 17), (32, 15)):
        out += path("M%s %s Q24 %s %s %s" % (24 - r, y, y + 5, 24 + r, y), _fmEDGE, 1.0)
    return out


@icon("form_torus")
def _():
    out = ellipse(24, 24, 19, 14, BLUE[1], _fmEDGE, 1.4) + ellipse(24, 22, 8, 4.5, DARK, _fmEDGE, 1.4)
    for a in range(0, 360, 45):
        c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
        out += line(24 + 8 * c, 22 + 4.5 * s_, 24 + 19 * c, 24 + 14 * s_, _fmEDGE, 1.0)
    return out + ellipse(24, 23, 13.5, 9, "none", _fmEDGE, 1.0)


@icon("form_quadball")
def _():
    out = circle(24, 24, 17, BLUE[1], _fmEDGE, 1.4)
    out += path("M12 16 Q24 12 36 16 Q38 25 34 35 Q24 39 14 35 Q10 25 12 16 Z", _fmEDGE, 1.2, BLUE[0])
    out += path("M24 13.5 V37.5", _fmEDGE, 1.0) + path("M11.2 25 Q24 27 36.8 25", _fmEDGE, 1.0)
    for a, b in (((12, 16), (11, 13)), ((36, 16), (37, 13)), ((34, 35), (36, 36)), ((14, 35), (12, 36))):
        out += line(*a, *b, _fmEDGE, 1.2)
    return out


@icon("form_pipe")
def _():
    out = path("M8 36 Q20 36 22 24 Q24 11 40 12", _fmEDGE, 13.5) + path("M8 36 Q20 36 22 24 Q24 11 40 12", BLUE[1], 11)
    out += path("M8 36 Q20 36 22 24 Q24 11 40 12", ORANGE, 1.8, extra='stroke-dasharray="4 3"')
    return out + pt(8, 36) + pt(40, 12)


@icon("form_face")
def _():
    out = poly([(8, 16), (30, 8), (41, 28), (15, 39)], BLUE[1], 'stroke="%s" stroke-width="1.2"' % _fmEDGE)
    return out + pt(8, 16) + pt(30, 8) + pt(41, 28) + circle(15, 39, 3, ORANGE)


@icon("form_extrude")
def _():
    out = ""
    x = [(6, 38), (17, 32), (27, 39), (40, 33)]
    for (a, b), (c, d) in zip(x, x[1:]):
        for k in range(2):
            out += poly([(a, b - 11 * k), (c, d - 11 * k), (c, d - 11 * k - 11), (a, b - 11 * k - 11)],
                        BLUE[k], 'stroke="%s" stroke-width="0.9"' % _fmEDGE)  # fmt: skip
    for (a, b), (c, d) in zip(x, x[1:]):
        out += line(a, b, c, d, ORANGE, 2.6)
    return out + arrow(44, 28, 44, 8, WHITE, 2.2)


@icon("form_revolve")
def _():
    out = path("M10 14 Q24 21 38 14 Q34 24 40 36 Q24 45 8 36 Q14 24 10 14 Z", _fmEDGE, 1.4, BLUE[1])
    out += path("M12.5 25 Q24 31 35.5 25", _fmEDGE, 1.0) + path("M18 17 Q21 28 17 40", _fmEDGE, 1.0) + path("M30 17 Q27 28 31 40", _fmEDGE, 1.0)
    out += path("M10 14 Q14 24 8 36", ORANGE, 2.8) + line(24, 4, 24, 44, STROKE, 1.4, 'stroke-dasharray="5 2.5 1.5 2.5"')
    return out + path("M17 8 Q24 12 31 8", WHITE, 2) + poly([(33, 5), (33, 11), (28, 9)], WHITE)


@icon("form_sweep")
def _():
    rows = [(6, 40), (12, 28), (24, 22), (32, 10)]
    out = ""
    for (a, b), (c, d) in zip(rows, rows[1:]):
        for k in range(2):
            out += poly([(a + 6 * k, b), (c + 6 * k, d), (c + 6 * k + 6, d), (a + 6 * k + 6, b)],
                        BLUE[k], 'stroke="%s" stroke-width="0.9"' % _fmEDGE)  # fmt: skip
    return out + path("M30 42 Q32 32 42 24", STROKE, 1.6, extra='stroke-dasharray="3 2"') + line(6, 40, 18, 40, ORANGE, 2.8)


@icon("form_loft")
def _():
    out = path("M8 38 Q15 24 14 10 Q24 5 34 10 Q33 24 40 38 Q24 46 8 38 Z", _fmEDGE, 1.2, BLUE[1])
    out += path("M20 8 Q20 24 17 41", _fmEDGE, 1.0) + path("M28 8 Q28 24 31 41", _fmEDGE, 1.0) + path("M13 25 Q24 30 35 25", _fmEDGE, 1.0)
    return out + path("M8 38 Q24 46 40 38", ORANGE, 2.6) + path("M14 10 Q24 15 34 10", ORANGE, 2.6)


@icon("form_wrap_mesh")
def _():
    # a rough mesh (triangles) inside, the calm clay round one half of it
    out = path("M9 30 L13 16 L24 9 L35 15 L39 29 L31 39 L17 39 Z", _fmEDGE, 1.2, GREY[1])
    for a, b in (((13, 16), (24, 24)), ((24, 9), (24, 24)), ((9, 30), (24, 24)), ((17, 39), (24, 24)), ((24, 24), (35, 15)),
                 ((24, 24), (39, 29)), ((24, 24), (31, 39)), ((9, 30), (17, 39)), ((13, 16), (24, 9))):  # fmt: skip
        out += line(*a, *b, _fmEDGE, 1.0)
    out += path("M24 5 Q43 6 44 25 Q43 43 24 44 Z", _fmEDGE, 1.2, BLUE[1])
    return out + path("M24 18 Q34 18 43 20", _fmEDGE, 1.0) + path("M24 32 Q34 32 42 33", _fmEDGE, 1.0) + path("M34 7 Q38 24 34 42", _fmEDGE, 1.0)


@icon("form_edit_form")
def _():
    out = _fm_clay(up=_fm_hill(9), hot=[(1, 1)], oy=19)
    return out + arrow(24, 21, 24, 3, GREEN, 2.4) + arrow(25, 20, 41, 27, RED, 2.4) + arrow(23, 20, 7, 27, DBLUE[1], 2.4)


@icon("form_sculpt")
def _():
    out = _fm_clay(up=_fm_hill(8), hot=[(1, 1), (0, 1), (1, 0)], oy=20)
    out += ellipse(24, 23, 11, 6, "none", ORANGE, 2.4)
    return out + line(27, 20, 39, 6, DARK, 5.2) + line(27, 20, 39, 6, GREY[0], 3.0) + circle(26, 21.5, 2.8, ORANGE)


@icon("form_insert_edge")
def _():
    return _fm_clay(edges=[((1.5, 0), (1.5, 1)), ((1.5, 1), (1.5, 2)), ((1.5, 2), (1.5, 3))]) + plus_badge(39, 11, 6.5)


@icon("form_subdivide")
def _():
    out = _fm_clay(hot=[(1, 1)])
    return out + line(*_fm_at(1.5, 1), *_fm_at(1.5, 2), ORANGE, 2.2) + line(*_fm_at(1, 1.5), *_fm_at(2, 1.5), ORANGE, 2.2)


@icon("form_insert_point")
def _():
    out = _fm_clay(hot=[(1, 1)], edges=[((1, 1.5), (2, 1.5))])
    return out + circle(*_fm_at(1, 1.5), 3, ORANGE) + circle(*_fm_at(2, 1.5), 3, ORANGE)


@icon("form_merge_edge")
def _():
    out = _fm_clay(1, 3, s=0.95, ox=17, oy=14) + _fm_clay(1, 3, s=0.95, ox=37, oy=14)
    at = lambda u, v, x: _fm_at(u, v, 0, 0.95, x, 14)
    out += line(*at(1, 0, 17), *at(1, 3, 17), ORANGE, 2.8) + line(*at(0, 0, 37), *at(0, 3, 37), ORANGE, 2.8)
    return out + arrow(4, 41, 12, 41, WHITE, 2, 4.5) + arrow(28, 41, 20, 41, WHITE, 2, 4.5)


@icon("form_bridge")
def _():
    out = path("M5 40 V24 H15 V40 Z", _fmEDGE, 1.2, GREY[1]) + path("M33 40 V24 H43 V40 Z", _fmEDGE, 1.2, GREY[1])
    out += path("M5 24 Q8 6 24 6 Q40 6 43 24 H33 Q32 16 24 16 Q16 16 15 24 Z", _fmEDGE, 1.2, BLUE[1])
    for a, b in (((24, 6), (24, 16)), ((10.5, 11), (17, 18)), ((37.5, 11), (31, 18))):
        out += line(*a, *b, _fmEDGE, 1.0)
    return out + line(5, 24, 15, 24, ORANGE, 2.8) + line(33, 24, 43, 24, ORANGE, 2.8)


@icon("form_fill_hole")
def _():
    out = _fm_clay(gone=[(1, 1)])
    a, b, c, d = _fm_at(1, 1), _fm_at(2, 1), _fm_at(2, 2), _fm_at(1, 2)
    m = _fm_at(1.5, 1.5)
    for p, q in ((a, b), (b, c), (c, d), (d, a)):
        out += poly([p, q, m], BLUE[1], 'stroke="%s" stroke-width="0.9"' % _fmEDGE) + line(*p, *q, ORANGE, 2.2)
    return out


@icon("form_erase_fill")
def _():
    out = _fm_clay(hot=[(1, 1)], edges=[])
    x, y = _fm_at(1.5, 1.5)
    return out + line(x - 5, y - 5, x + 5, y + 5, RED, 3) + line(x + 5, y - 5, x - 5, y + 5, RED, 3)


@icon("form_weld_vertices")
def _():
    out = poly([(4, 10), (20, 24), (4, 38)], GREY[1], 'stroke="%s" stroke-width="1"' % _fmEDGE)
    out += poly([(44, 10), (28, 24), (44, 38)], GREY[1], 'stroke="%s" stroke-width="1"' % _fmEDGE)
    out += circle(20, 24, 3, ORANGE) + circle(28, 24, 3, ORANGE)
    return out + arrow(15, 8, 23, 17, WHITE, 2, 5) + arrow(33, 8, 25, 17, WHITE, 2, 5)


@icon("form_unweld_edges")
def _():
    at = lambda u, v, x: _fm_at(u, v, 0, 0.95, x, 14)
    out = _fm_clay(1, 3, s=0.95, ox=17, oy=14) + _fm_clay(1, 3, s=0.95, ox=38, oy=14)
    out += line(*at(1, 0, 17), *at(1, 3, 17), ORANGE, 2.8) + line(*at(0, 0, 38), *at(0, 3, 38), ORANGE, 2.8)
    return out + arrow(20, 42, 28, 42, WHITE, 2, 4.5) + arrow(12, 42, 4, 42, WHITE, 2, 4.5)


@icon("form_crease")
def _():
    up = lambda u, v: 9 - abs(u - 1.5) * 6
    return _fm_clay(up=up, n=3, m=3, oy=19, place=lambda u, v: _fm_at(u, v, 10 if u == 1.5 else 0, 1, 24, 19), gone=[(1, v) for v in range(3)]) + "".join(
        poly([_fm_at(a, v, h, 1, 24, 19), _fm_at(b, v, g, 1, 24, 19), _fm_at(b, v + 1, g, 1, 24, 19), _fm_at(a, v + 1, h, 1, 24, 19)],
             BLUE[k], 'stroke="%s" stroke-width="0.9"' % _fmEDGE)
        for v in range(3) for k, (a, h, b, g) in enumerate(((1, 0, 1.5, 11), (1.5, 11, 2, 0)))
    ) + line(*_fm_at(1.5, 0, 11, 1, 24, 19), *_fm_at(1.5, 3, 11, 1, 24, 19), ORANGE, 3)  # fmt: skip


@icon("form_un_crease")
def _():
    up = lambda u, v: 7 * math.exp(-((u - 2) ** 2) / 1.2)
    return _fm_clay(4, 3, up=up, hot=[(1, v) for v in range(3)] + [(2, v) for v in range(3)], s=0.9, oy=17) + line(
        *_fm_at(2, 0, 7, 0.9, 24, 17), *_fm_at(2, 3, 7, 0.9, 24, 17), ORANGE, 2.2, 'stroke-dasharray="3 3"')  # fmt: skip


@icon("form_bevel_edge")
def _():
    out = _fm_clay(4, 3, hot=[(1, v) for v in range(3)] + [(2, v) for v in range(3)], s=0.9)
    at = lambda u, v: _fm_at(u, v, 0, 0.9)
    return out + line(*at(1, 0), *at(1, 3), ORANGE, 2.8) + line(*at(3, 0), *at(3, 3), ORANGE, 2.8)


@icon("form_slide_edge")
def _():
    out = _fm_clay(edges=[((1.35, 0), (1.35, 3))])
    a, b = _fm_at(1.5, 1.5), _fm_at(2.7, 1.5)
    return out + arrow(*a, *b, DARK, 2.4, 5.5)


@icon("form_smooth")
def _():
    return path("M5 20 L13 8 L20 19 L28 7 L35 18 L43 9", GREY[2], 2.2) + path(
        "M5 36 Q13 28 20 33 Q28 38 35 32 Q40 28 43 32 V42 H5 Z", _fmEDGE, 1.2, BLUE[1]) + arrow(24, 19, 24, 29, WHITE, 2.2, 5)  # fmt: skip


@icon("form_cylindrify")
def _():
    out = path("M9 12 L18 7 L32 8 L39 14 L30 19 L16 18 Z", _fmEDGE, 1.0, GREY[1])
    out += ellipse(24, 34, 15, 7, BLUE[1], _fmEDGE, 1.4) + ellipse(24, 34, 7, 3.2, DARK, _fmEDGE, 1.2)
    return out + arrow(24, 18, 24, 27, ORANGE, 2.4, 5.5)


@icon("form_pull")
def _():
    out = path("M4 34 Q24 20 44 34 V43 H4 Z", _fmEDGE, 1.2, GREY[1])
    for x, y in ((10, 8), (19, 6), (29, 6), (38, 8)):
        out += circle(x, y, 2.4, ORANGE) + arrow(x, y + 4, x, 24 if 15 < x < 33 else 27, WHITE, 1.8, 4.5)
    return out + path("M10 8 Q24 4 38 8", BLUE[2], 1.6)


@icon("form_flatten")
def _():
    out = path("M6 14 Q13 4 20 13 Q28 22 34 12 Q38 6 42 12", GREY[2], 2.2)
    out += poly([(4, 38), (16, 30), (44, 30), (32, 38)], BLUE[1], 'stroke="%s" stroke-width="1.2"' % _fmEDGE)
    return out + arrow(13, 14, 13, 28, ORANGE, 2.2, 5) + arrow(34, 14, 34, 28, ORANGE, 2.2, 5)


@icon("form_straighten")
def _():
    pts = ((7, 18), (16, 7), (26, 19), (36, 9))
    out = path("M7 18 L16 7 L26 19 L36 9", GREY[2], 1.8) + line(5, 36, 43, 36, BLUE[1], 2.8)
    for x, y in pts:
        out += circle(x, y, 2.3, GREY[1]) + circle(x + 3, 36, 2.8, ORANGE)
    return out + arrow(22, 22, 22, 31, WHITE, 2, 5)


@icon("form_match")
def _():
    out = _fm_clay(3, 2, s=0.95, ox=20, oy=20)
    a, b = _fm_at(0, 0, 0, 0.95, 20, 20), _fm_at(3, 0, 0, 0.95, 20, 20)
    out += line(*a, *b, ORANGE, 2.8)
    return out + path("M14 8 Q30 2 43 20", GREEN, 2.8) + arrow(29, 23, 34, 14, WHITE, 2, 5)


@icon("form_interpolate")
def _():
    out = path("M5 34 Q14 8 24 24 Q34 40 43 12", BLUE[1], 3)
    for x, y in ((5, 34), (14, 19.5), (24, 24), (34, 29.5), (43, 12)):
        out += circle(x, y, 2.8, ORANGE)
    return out


@icon("form_thicken")
def _():
    a, b, c, d = _fm_at(0, 3, -7), _fm_at(3, 3, -7), _fm_at(3, 0, -7), _fm_at(0, 3)
    out = poly([a, b, _fm_at(3, 3), d], BLUE[1], 'stroke="%s" stroke-width="0.9"' % _fmEDGE)
    out += poly([b, c, _fm_at(3, 0), _fm_at(3, 3)], BLUE[2], 'stroke="%s" stroke-width="0.9"' % _fmEDGE)
    return out + _fm_clay() + arrow(7, 34, 7, 45, ORANGE, 2.2, 4.5)


def _fm_flake(x, y, r, colour):
    out = ""
    for a in (30, 90, 150):
        c, s_ = r * math.cos(math.radians(a)), r * math.sin(math.radians(a))
        out += line(x - c, y - s_, x + c, y + s_, colour, 2.2)
    return out


@icon("form_freeze")
def _():
    return _fm_clay(hot=[(1, 1), (0, 1), (1, 0), (0, 0)]) + _fm_flake(36, 35, 9, DBLUE[1])


@icon("form_un_freeze")
def _():
    return _fm_clay() + _fm_flake(36, 35, 9, GREY[2]) + line(27, 44, 45, 26, RED, 2.8)


@icon("form_delete")
def _():
    out = _fm_clay(gone=[(1, 1)])
    x, y = _fm_at(1.5, 1.5)
    return out + line(30, 31, 42, 43, RED, 3.4) + line(42, 31, 30, 43, RED, 3.4)


def _fm_half(sign, fill):
    x = lambda v: 24 + sign * v
    out = path("M24 10 Q%s 8 %s 20 Q%s 38 24 38 Z" % (x(16), x(18), x(15)), _fmEDGE, 1.3, fill)
    return out + path("M24 23 Q%s 24 %s 22" % (x(10), x(17.5)), _fmEDGE, 1.0) + path("M%s 10 Q%s 24 %s 37" % (x(8), x(11), x(7)), _fmEDGE, 1.0)


@icon("form_mirror_internal")
def _():
    return _fm_half(-1, BLUE[1]) + _fm_half(1, GREY[0]) + _fm_mirror_line()


@icon("form_mirror_duplicate")
def _():
    left = path("M5 14 Q5 11 8 11 H15 Q18 11 18 14 V34 Q18 37 15 37 H8 Q5 37 5 34 Z", _fmEDGE, 1.3, BLUE[1])
    right = path("M30 14 Q30 11 33 11 H40 Q43 11 43 14 V34 Q43 37 40 37 H33 Q30 37 30 34 Z", _fmEDGE, 1.3, GREY[0])
    cross = "".join(line(x, 11, x, 37, _fmEDGE, 1.0) + line(x - 6.5, 24, x + 6.5, 24, _fmEDGE, 1.0) for x in (11.5, 36.5))
    return left + right + cross + _fm_mirror_line()


def _fm_petals(gap, first=BLUE[1], rest=GREY[0]):
    out = ""
    for k in range(6):
        a, b = math.radians(60 * k - 90), math.radians(60 * k - 30)
        mid = (a + b) / 2
        ox, oy = 24 + gap * math.cos(mid), 24 + gap * math.sin(mid)
        p, q = (ox + 17 * math.cos(a), oy + 17 * math.sin(a)), (ox + 17 * math.cos(b), oy + 17 * math.sin(b))
        out += poly([(ox, oy), p, q], first if k == 0 else rest, 'stroke="%s" stroke-width="1.1" stroke-linejoin="round"' % _fmEDGE)
    return out


@icon("form_circular_internal")
def _():
    return _fm_petals(0) + circle(24, 24, 3, GREEN)


@icon("form_circular_duplicate")
def _():
    out = ""
    for k in range(5):
        a = math.radians(72 * k - 90)
        out += circle(24 + 15 * math.cos(a), 24 + 15 * math.sin(a), 6.2, BLUE[1] if k == 0 else GREY[0], _fmEDGE, 1.2)
    return out + circle(24, 24, 3, GREEN)


@icon("form_clear_symmetry")
def _():
    return _fm_half(-1, GREY[1]) + _fm_half(1, GREY[0]) + _fm_mirror_line() + line(30, 32, 43, 45, RED, 3.4) + line(43, 32, 30, 45, RED, 3.4)


@icon("form_isolate_symmetry")
def _():
    return _fm_half(-1, GREY[1]) + _fm_half(1, GREY[0]) + _fm_mirror_line() + path(
        "M31 14 Q38 13 40.5 21 L33 22.5 Z", ORANGE, 1.6, BLUE[1])  # fmt: skip


@icon("form_display_mode")
def _():
    return _fm_soft(_fm_CUBE, _fm_CUBE_LINES, GREY[0]) + path("M6 9 L25 2.5 L43 9 V36 L24.5 45.5 L6 36 Z", BLUE[1], 1.8)


@icon("form_display_box")
def _():
    return block(0, 0, 0, 22, 22, 20, BLUE, 24, 26)


@icon("form_display_frame")
def _():
    out = circle(24, 25, 13, GREY[0], _fmEDGE, 1.2)
    out += path("M6 13 L25 6 L43 13 V35 L24.5 44 L6 35 Z", BLUE[1], 1.8) + path("M6 13 L24.5 20 L43 13", BLUE[1], 1.8) + line(24.5, 20, 24.5, 44, BLUE[1], 1.8)
    return out


@icon("form_display_smooth")
def _():
    return circle(24, 24, 17, BLUE[1], _fmEDGE, 1.2) + path("M7.5 20 Q24 31 40.5 20", _fmEDGE, 1.2) + path("M20 7.5 Q31 24 24 41", _fmEDGE, 1.2)


@icon("form_analysis")
def _():
    # a wall cut open, thin and red on one side
    out = path("M5 36 Q6 8 24 8 Q42 8 43 36 H33 Q32 14 25 13 Q11 13 9 36 Z", _fmEDGE, 1.3, GREY[0])
    out += path("M5 36 Q6 14 16 10 L17.5 15 Q10 20 9 36 Z", _fmEDGE, 0.8, RED)
    out += path("M36 13 Q42 20 43 36 H33 Q32.6 26 30.5 20 Z", _fmEDGE, 0.8, GREEN)
    return out + line(4, 41, 10, 41, ORANGE, 2.4) + line(4, 38.5, 4, 43.5, ORANGE, 1.6) + line(10, 38.5, 10, 43.5, ORANGE, 1.6)


@icon("form_repair_body")
def _():
    out = _fm_clay(gone=[(2, 2)], edges=[]) + circle(*_fm_at(2, 2), 3.2, RED)
    return out + line(28, 42, 38, 32, GREY[1], 5) + circle(40, 30, 5.5, "none", GREY[1], 4)


@icon("form_make_uniform")
def _():
    out = ""
    for y, xs in ((5, (4, 9, 24, 29, 44)), (28, (4, 14, 24, 34, 44))):
        for k, (a, b) in enumerate(zip(xs, xs[1:])):
            out += poly([(a, y), (b, y), (b, y + 14), (a, y + 14)], (GREY if y == 5 else BLUE)[k % 2], 'stroke="%s" stroke-width="1"' % _fmEDGE)
    return out + arrow(24, 20, 24, 27, WHITE, 2, 4.5)


@icon("form_convert")
def _():
    out = block(0, 0, 0, 13, 13, 13, GREY, 13, 19) + circle(35, 33, 10.5, BLUE[1], _fmEDGE, 1.2)
    out += path("M25 31 Q35 38 45 31", _fmEDGE, 1.0) + path("M33 22.7 Q40 33 35 43.4", _fmEDGE, 1.0)
    return out + path("M27 7 Q37 7 38 17", WHITE, 2.2) + poly([(34, 15), (42, 15), (38, 21)], WHITE)


@icon("form_better_performance")
def _():
    out = path("M7 34 A17 17 0 1 1 41 34", BLUE[1], 4)
    for a in (180, 225, 270, 315, 360):
        c, s_ = math.cos(math.radians(a)), math.sin(math.radians(a))
        out += line(24 + 11 * c, 32 + 11 * s_, 24 + 13.5 * c, 32 + 13.5 * s_, STROKE, 1.8)
    return out + line(24, 32, 34, 22, ORANGE, 3) + circle(24, 32, 3.4, ORANGE)


@icon("form_finish")
def _():
    return _fm_soft(_fm_CUBE, _fm_CUBE_LINES, GREY[0]) + circle(37, 36, 9, GREEN) + path("M32.5 36 L36 39.5 L42 32.5", WHITE, 2.8)


@icon("form_cancel")
def _():
    return _fm_soft(_fm_CUBE, _fm_CUBE_LINES, GREY[0]) + circle(37, 36, 9, RED) + line(33.5, 32.5, 40.5, 39.5, WHITE, 2.8) + line(40.5, 32.5, 33.5, 39.5, WHITE, 2.8)
