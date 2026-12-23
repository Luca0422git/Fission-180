# SPDX-License-Identifier: LGPL-2.1-or-later
# RENDER workspace icons (track F): the workspace, Render, Scene Settings. Run inside
# make_icons.py's namespace (poly, circle, ellipse, ... are its helpers). Original artwork in the
# style of the existing icons.
# flake8: noqa


def _render_ball(cx, cy, r):
    """A lit ball standing on its shadow."""
    return (
        ellipse(cx + r * 0.35, cy + r * 0.95, r * 1.15, r * 0.3, DARK)
        + circle(cx, cy, r, BLUE[2])
        + circle(cx - r * 0.12, cy - r * 0.12, r * 0.78, BLUE[1])
        + circle(cx - r * 0.24, cy - r * 0.26, r * 0.44, BLUE[0])
        + circle(cx - r * 0.33, cy - r * 0.38, r * 0.16, "#ffffff")
    )


@icon("workspace_render")
def _():
    # a lit ball in front of a picture's frame
    return (
        rect(5, 7, 38, 30, DARK, 2, 'stroke="%s" stroke-width="2.0"' % WHITE)
        + _render_ball(22, 22, 10.5)
        + circle(36, 14, 3.2, GOLD[1])
    )


@icon("render_picture")
def _():
    # a picture of the ball, and the arrow out of it: a file
    return (
        rect(4, 6, 33, 27, DARK, 2, 'stroke="%s" stroke-width="2.0"' % WHITE)
        + _render_ball(19, 19, 9)
        + arrow(27, 38, 43, 38, GREEN, 3.0, 6.0)
    )


@icon("render_scene")
def _():
    # a studio lamp shining on a ball
    return (
        poly([(6, 8), (19, 4), (23, 16), (10, 20)], GOLD[1], 'stroke="%s" stroke-width="1.0"' % DARK)
        + line(9, 19, 9, 41, WHITE, 2.0)
        + line(4, 41, 14, 41, WHITE, 2.0)
        + poly([(23, 16), (10, 20), (22, 38), (40, 26)], GOLD[1], 'opacity="0.28"')
        + _render_ball(31, 31, 8.5)
    )


@icon("render_canvas")
def _():
    # half of the ball drawn as lines, as the 3D view has it, half of it lit
    return (
        rect(4, 7, 40, 32, DARK, 2, 'stroke="%s" stroke-width="2.0"' % WHITE)
        + _render_ball(24, 22, 11)
        + poly([(5, 8), (24, 8), (24, 38), (5, 38)], DARK, 'opacity="0.80"')
        + '<path d="M24 11 A11 11 0 0 0 24 33" fill="none" stroke="%s" stroke-width="2.0"/>' % WHITE
        + line(24, 5, 24, 43, GREEN, 2.4)
    )


@icon("render_lamps")
def _():
    # a soft box and a spot, their light meeting on the ground
    return (
        poly([(4, 10), (15, 4), (20, 14), (9, 20)], WHITE, 'stroke="%s" stroke-width="1.0"' % DARK)
        + poly([(20, 14), (9, 20), (17, 41), (32, 41)], GOLD[1], 'opacity="0.30"')
        + poly([(33, 5), (42, 9), (38, 17), (30, 13)], GOLD[1], 'stroke="%s" stroke-width="1.0"' % DARK)
        + poly([(30, 13), (38, 17), (34, 41), (18, 41)], GOLD[1], 'opacity="0.45"')
        + line(5, 42, 43, 42, WHITE, 2.0)
    )


@icon("render_turntable")
def _():
    # the ball on a turning plate
    return (
        ellipse(24, 35, 19, 7, DARK, 'stroke="%s" stroke-width="2.0"' % WHITE)
        + _render_ball(24, 20, 11)
        + arrow(14, 44, 35, 43, GREEN, 3.0, 6.0)
    )
