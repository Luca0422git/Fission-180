# SPDX-License-Identifier: LGPL-2.1-or-later
# The Electronics Cooling study: its study picture, COOLING on SETUP, its items, its results.
# Run inside make_icons.py's namespace (rect, path, arrow, ... are its helpers).
# Original artwork in the style of the existing icons.
# flake8: noqa

_AIR = "#36a9e0"
_AIR_D = "#2f7fbf"
_HOTRED = "#ef6f6c"
_YELLOW = "#f2d24a"
_BOARD = "#3f9e63"
_BOARD_D = "#2f7a4c"
_CHIPGREY = "#4a525e"


def _fan_blades(cx, cy, r, color=_AIR, n=5):
    out = ""
    for i in range(n):
        a = 2 * math.pi * i / n - math.pi / 2
        x0, y0 = cx + 0.2 * r * math.cos(a), cy + 0.2 * r * math.sin(a)
        x1, y1 = cx + 0.92 * r * math.cos(a - 0.12), cy + 0.92 * r * math.sin(a - 0.12)
        x2, y2 = cx + 0.92 * r * math.cos(a + 0.72), cy + 0.92 * r * math.sin(a + 0.72)
        out += poly([(x0, y0), (x1, y1), ((x1 + x2) / 2 + 0.05 * (x1 + x2 - 2 * cx), (y1 + y2) / 2 + 0.05 * (y1 + y2 - 2 * cy)), (x2, y2)], color)
    return out


def _hot_chip(cx, cy, s):
    out = ""
    for i in (-1, 0, 1):
        out += line(cx + i * s * 0.55, cy - s * 1.35, cx + i * s * 0.55, cy + s * 1.35, GREY[1], 1.8)
        out += line(cx - s * 1.35, cy + i * s * 0.55, cx + s * 1.35, cy + i * s * 0.55, GREY[1], 1.8)
    return out + rect(cx - s, cy - s, 2 * s, 2 * s, _CHIPGREY, 1.5) + circle(cx, cy, s * 0.42, _HOTRED)


def _breeze(x0, x1, y, color=_AIR, w=2.4, h=4.0):
    m = (x1 - x0) / 2.0
    return path(
        "M %.1f %.1f C %.1f %.1f, %.1f %.1f, %.1f %.1f C %.1f %.1f, %.1f %.1f, %.1f %.1f"
        % (x0, y, x0 + m * 0.4, y - h, x0 + m * 0.7, y - h, x0 + m, y,
           x0 + m * 1.3, y + h, x0 + m * 1.6, y + h, x1, y),
        color,
        w,
    )


@icon("sim_electronics_cooling")
def _():
    return (
        rect(5, 31, 38, 7, _BOARD, 1.2)
        + rect(5, 36, 38, 2.4, _BOARD_D, 1.0)
        + rect(17, 21, 14, 10, _CHIPGREY, 1.2)
        + rect(19.5, 23.5, 9, 5, _HOTRED, 1.0)
        + line(9, 31, 9, 27, GREY[1], 2.6)
        + line(38, 31, 38, 25, GREY[1], 2.6)
        + _breeze(5, 31, 8)
        + _breeze(5, 31, 15)
        + arrow(30, 8, 43, 8, _AIR, 2.4, 5.5)
        + arrow(30, 15, 43, 15, _AIR, 2.4, 5.5)
    )


@icon("sim_cooling")
def _():
    return (
        rect(4, 6, 27, 27, GREY[1], 3)
        + circle(17.5, 19.5, 11.6, "#ffffff")
        + _fan_blades(17.5, 19.5, 11)
        + circle(17.5, 19.5, 3.0, _CHIPGREY)
        + _hot_chip(34, 34, 6.4)
    )


@icon("sim_fan")
def _():
    return (
        rect(6, 6, 36, 36, GREY[1], 4)
        + circle(24, 24, 15.6, "#ffffff")
        + _fan_blades(24, 24, 15)
        + circle(24, 24, 4.0, _CHIPGREY)
        + "".join(circle(x, y, 1.6, _CHIPGREY) for x in (10, 38) for y in (10, 38))
    )


@icon("sim_vent")
def _():
    out = rect(6, 8, 30, 32, GREY[1], 3)
    for y in (13, 19, 25, 31):
        out += rect(10, y, 22, 3.2, _CHIPGREY, 1.4)
    return out + arrow(27, 20.6, 44, 14, _AIR, 2.4, 5.5) + arrow(27, 32.6, 44, 27, _AIR, 2.4, 5.5)


@icon("sim_circuit_board")
def _():
    copper = "#e8b45a"
    return (
        poly([(4, 28), (24, 17), (44, 28), (24, 39)], _BOARD)
        + poly([(4, 28), (24, 39), (24, 42.5), (4, 31.5)], _BOARD_D)
        + poly([(24, 39), (44, 28), (44, 31.5), (24, 42.5)], _BOARD_D)
        + poly([(17, 23), (24, 27), (24, 30), (17, 26)], _CHIPGREY)
        + poly([(31, 23), (24, 27), (24, 30), (31, 26)], _CHIPGREY)
        + poly([(17, 23), (24, 19), (31, 23), (24, 27)], "#6b7482")
        + line(9.5, 28, 16, 31.6, copper, 1.7)
        + line(16, 31.6, 20, 29.4, copper, 1.7)
        + line(38.5, 28, 31, 32.1, copper, 1.7)
        + line(31, 32.1, 27.5, 30.2, copper, 1.7)
        + circle(9.5, 28, 1.6, copper)
        + circle(38.5, 28, 1.6, copper)
    )


@icon("sim_airflow")
def _():
    return (
        _breeze(4, 24, 12)
        + arrow(23, 12, 34, 12, _AIR, 2.4, 5.5)
        + _breeze(4, 24, 22)
        + arrow(23, 22, 34, 22, _AIR, 2.4, 5.5)
        + _breeze(4, 24, 32)
        + arrow(23, 32, 31, 32, _AIR, 2.4, 5.5)
        + rect(36.3, 16, 5.4, 21, GREY[0], 2.7)
        + circle(39, 38, 5.2, GREY[0])
        + circle(39, 38, 3.4, _HOTRED)
        + rect(38, 25, 2, 12, _HOTRED, 1)
    )


@icon("simr_cooling")
def _():
    bar = "".join(
        rect(39, 6 + i * 7.2, 4.5, 7.4, c)
        for i, c in enumerate([_HOTRED, _YELLOW, "#3cc46a", "#36c3e0", "#3b6fe0"])
    )
    return (
        rect(4, 6, 31, 36, GREY[1], 3)
        + rect(7, 9, 25, 30, "#dff2ff", 1.5)
        + rect(14, 24, 11, 8, _HOTRED, 1.2)
        + path("M 9 36 C 11 26, 9 18, 17 17 C 24 16, 26 14, 26 11", _AIR, 2.0)
        + path("M 30 36 C 29 30, 30 26, 29 21", _AIR, 2.0)
        + arrow(26, 15, 26, 10, _AIR_D, 2.0, 4.5)
        + arrow(29, 24, 29, 18, _AIR_D, 2.0, 4.5)
        + bar
    )
