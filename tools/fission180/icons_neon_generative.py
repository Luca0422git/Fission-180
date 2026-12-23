# SPDX-License-Identifier: LGPL-2.1-or-later
# Neon Lights hand-made icons for the GENERATIVE DESIGN workspace (icons_generative.py). Helpers:
# icons_neon__kit.py. Original line art in the set's style.
# flake8: noqa


def nb_web(c=NB_P):
    """The branches between the bosses."""
    return (
        nl("M14 31 C17 25 20 25 23 21 C26 18 28 16 31 15", c, NW, glow=0.12)
        + nl("M34 32 C32 27 27 27 23 21", c, NW, glow=0.12)
        + nl("M38 31 C39 26 39 22 37 18", c, NW, glow=0.12)
    )


def nb_boss(cx, cy, r, c=NB_S):
    return ncircle(cx, cy, r, c, NW, fo=0.16) + ndot(cx, cy, c, r * 0.28)


@neon_icon("workspace_generative")
def _():
    return nb_web() + nb_boss(11, 37, 6.5) + nb_boss(37, 38, 6.5) + nb_boss(36, 11, 7)


@neon_icon("gen_study")
def _():
    return nb_web(NB_T) + nb_boss(11, 37, 6.5) + nb_boss(37, 38, 6.5) + nb_boss(36, 11, 7)


@neon_icon("gen_new_study")
def _():
    return nb_web(NB_P) + nb_boss(11, 37, 6.5) + nb_boss(36, 11, 7) + nb_plus_badge(38, 38, 7.5)


@neon_icon("gen_keep")
def _():
    return nb_box(-9, -9, 0, 18, 18, 9, NB_P, 21, 32) + nl("M31 14 L36 19 L44 7", NB_S, 2.4, glow=0.2)


@neon_icon("gen_avoid")
def _():
    return (
        nb_box(-7, -7, 0, 14, 14, 13, NB_A, 25, 33)
        + nl("M5 42 C3 16 14 6 27 6", NB_P, NW, glow=0.12)
        + nl("M34 13 L44 13", NB_A, 2.4, glow=0.2)
    )


@neon_icon("gen_start")
def _():
    return nb_box(-13, -10, 0, 26, 20, 14, NB_P, 24, 33) + nl("M12 28 C18 20 25 30 35 21", NB_S, 2.6, glow=0.2)


@neon_icon("gen_symmetry")
def _():
    return (
        nl("M19 8 C6 14 6 32 19 40", NB_S, 2.0, glow=0.2)
        + nl("M29 8 C42 14 42 32 29 40", NB_P, NW, glow=0.12)
        + nl("M24 4 L24 44", NB_T, NI, dash="3 2.6", cap="butt", glow=0.1)
    )


@neon_icon("gen_space")
def _():
    return nb_box(-14, -11, 0, 28, 22, 18, NB_T, 24, 34) + nb_boss(16, 28, 4.6) + nb_boss(33, 27, 4.6)


@neon_icon("gen_objective")
def _():
    return (
        nb_line(24, 9, 24, 41, NB_P)
        + nb_line(15, 42, 33, 42, NB_P)
        + nb_line(8, 16, 40, 10, NB_P)
        + nl("M2 28 L8 16 L14 28 Z", NB_T, NW, glow=0.1)
        + nl("M34 22 L40 10 L46 22 Z", NB_S, NW, glow=0.1)
    )


@neon_icon("gen_ways")
def _():
    return (
        nb_line(6, 41, 42, 41, NB_P)
        + nb_line(9, 36, 39, 36, NB_P)
        + nb_line(12, 31, 36, 31, NB_P)
        + npoly([(20, 4), (28, 4), (28, 20), (24, 25), (20, 20)], NB_S, NW, 0.14)
        + nb_line(20, 14, 28, 10, NB_S)
    )


@neon_icon("gen_generate")
def _():
    return nb_web() + nb_boss(11, 37, 6) + nb_boss(36, 11, 6.5) + npoly([(32, 30), (32, 43), (43, 36.5)], NB_T, 2.0, 0.24)


@neon_icon("gen_outcome")
def _():
    return nb_web(NB_S) + nb_boss(11, 37, 6, NB_P) + nb_boss(37, 38, 6, NB_P) + nb_boss(36, 11, 6.5, NB_P)


@neon_icon("gen_explore")
def _():
    out = ""
    for i, (x, y) in enumerate(((4, 6), (26, 6), (4, 27), (26, 27))):
        c = NB_S if i == 1 else NB_P
        out += ncut(x, y, 18, 16, c, 4, fo=0.10 if i == 1 else 0.0)
        out += nl("M%d %d Q%d %d %d %d" % (x + 4, y + 12, x + 5 + 2 * i, y + 5, x + 14, y + 4), NB_T, NW, glow=0.1)
    return out


@neon_icon("gen_make")
def _():
    return nb_web() + nb_boss(11, 37, 6) + nb_boss(36, 11, 6.5) + nb_arrow(38, 25, 38, 44, NB_T, 2.2, 6)
