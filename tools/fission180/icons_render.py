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
