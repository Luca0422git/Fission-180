# SPDX-License-Identifier: LGPL-2.1-or-later
# Shape Optimization (SIMULATION): the study, Preserve Region, Symmetry, Shape Criteria, Create Body.
# Run inside make_icons.py's namespace (poly, path, circle, arrow, ... are its helpers).
# Original artwork in the style of the existing icons.
# flake8: noqa


def _truss(face, edge, x=0.0, y=0.0):
    """A bracket on the left wall reaching right, with the holes an optimized part has."""
    return (
        path("M %.1f %.1f L %.1f %.1f L %.1f %.1f L %.1f %.1f Z" % (6 + x, 8 + y, 42 + x, 24 + y, 42 + x, 31 + y, 6 + x, 40 + y),
             edge, 1.6, face)
        + poly([(11 + x, 16 + y), (11 + x, 31 + y), (18 + x, 23.5 + y)], DARK)
        + poly([(15 + x, 17 + y), (25.5 + x, 21.5 + y), (21 + x, 23.5 + y)], DARK)
        + poly([(15 + x, 32 + y), (21 + x, 25.5 + y), (28 + x, 28.5 + y)], DARK)
        + poly([(25 + x, 24.5 + y), (29.5 + x, 23 + y), (36 + x, 25.6 + y), (31 + x, 27.4 + y)], DARK)
    )


@icon("sim_shape")
def _():
    return (
        rect(3, 5, 41, 38, "none", 2, 'stroke="%s" stroke-width="1.6" stroke-dasharray="4 3"' % GREY[2])
        + _truss(BLUE[1], BLUE[2])
    )


@icon("sim_preserve")
def _():
    return (
        poly([(5, 9), (43, 9), (43, 39), (5, 39)], GREY[1])
        + circle(24, 24, 13, OK_GREEN)
        + circle(24, 24, 6.5, DARK)
        + path("M 5 9 H 43 V 39 H 5 Z", GREY[2], 1.6)
    )


@icon("sim_shape_symmetry")
def _():
    return (
        poly([(20, 10), (20, 38), (4, 38), (4, 30), (12, 26)], BLUE[1])
        + poly([(28, 10), (28, 38), (44, 38), (44, 30), (36, 26)], GREY[1])
        + line(24, 4, 24, 44, TEAL, 2.2, 'stroke-dasharray="5 4"')
    )


@icon("sim_shape_criteria")
def _():
    return (
        poly([(8, 42), (13, 20), (35, 20), (40, 42)], BLUE[1])
        + circle(24, 12, 6, "none", BLUE[2], 3.0)
        + path("M 16 32 L 22 37 L 33 26", DARK, 3.4)
    )


@icon("sim_shape_create")
def _():
    return _truss(BLUE[1], BLUE[2], -2, -4) + plus_badge(37, 37)
