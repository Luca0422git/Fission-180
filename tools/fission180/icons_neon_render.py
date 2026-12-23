# SPDX-License-Identifier: LGPL-2.1-or-later
# Neon Lights hand-made icons for the RENDER workspace (icons_render.py): the workspace, Render,
# Scene Settings. Helpers: icons_neon__kit.py. Original line art in the set's style.
# flake8: noqa


def nb_lit_ball(cx, cy, r, c=NB_S):
    """A ball as a glowing outline with one arc of light on it."""
    k = r * 0.55
    return ncircle(cx, cy, r, c, NW, fo=0.18) + nl(
        "M%.2f %.2f A%.2f %.2f 0 0 1 %.2f %.2f" % (cx - k, cy, k, k, cx, cy - k), NB_T, NI, glow=0.1
    )


@neon_icon("workspace_render")
def _():
    return ncut(5, 7, 38, 32, NB_P, 5, fo=0.06) + nb_lit_ball(22, 24, 9.5) + ndot(36, 15, NB_T, 1.8)


@neon_icon("render_picture")
def _():
    return ncut(4, 6, 33, 27, NB_P, 5, fo=0.06) + nb_lit_ball(19, 19.5, 8) + nb_arrow(26, 40, 44, 40, NB_T, 1.8, 5)


@neon_icon("render_scene")
def _():
    return (
        npoly([(5, 9), (18, 4), (22, 15), (9, 20)], NB_P, NW, 0.15)
        + nb_line(9, 20, 9, 42, NB_P)
        + nb_line(4, 42, 14, 42, NB_P)
        + nl("M22 15 L36 21", NB_T, NI, dash="2.6 2", cap="butt", glow=0.1)
        + nl("M9 20 L23 36", NB_T, NI, dash="2.6 2", cap="butt", glow=0.1)
        + nb_lit_ball(33, 32, 8.5)
    )


@neon_icon("render_canvas")
def _():
    return (
        ncut(4, 7, 40, 32, NB_P, 5, fo=0.06)
        + nb_lit_ball(24, 23, 10)
        + nb_line(24, 4, 24, 43, NB_T)
    )


@neon_icon("render_lamps")
def _():
    return (
        npoly([(4, 10), (15, 4), (20, 14), (9, 20)], NB_P, NW, 0.15)
        + npoly([(33, 5), (42, 9), (38, 17), (30, 13)], NB_S, NW, 0.15)
        + nl("M15 18 L22 40", NB_T, NI, dash="2.6 2", cap="butt", glow=0.1)
        + nl("M34 16 L27 40", NB_T, NI, dash="2.6 2", cap="butt", glow=0.1)
        + nb_line(5, 42, 43, 42, NB_P)
    )


@neon_icon("render_turntable")
def _():
    return (
        nl("M5 34 A19 7 0 0 0 43 34 A19 7 0 0 0 5 34 Z", NB_P, NW, glow=0.1)
        + nb_lit_ball(24, 19, 10)
        + nb_arrow(14, 45, 36, 44, NB_T, 1.8, 5)
    )
