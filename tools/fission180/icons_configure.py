# SPDX-License-Identifier: LGPL-2.1-or-later
# The CONFIGURE panel (gap G-66): one block in two sizes with a table's lines (Create Configured
# Design), and the table with its active row (Configuration Table).
# Run inside make_icons.py's namespace (block, poly, path, ... are its helpers).
# Original artwork in the style of the existing icons.
# flake8: noqa


@icon("configure")
def _():
    return (
        block(0, 0, 0, 10, 10, 8, GREY, 15, 24)
        + block(0, 0, 0, 13, 13, 14, BLUE, 32, 26)
        + path("M6 42 H42", STROKE, 2)
        + path("M6 37 H18", STROKE, 2)
    )


@icon("configuration_table")
def _():
    return (
        poly([(6, 9), (42, 9), (42, 39), (6, 39)], GREY[0])
        + poly([(6, 9), (42, 9), (42, 16.5), (6, 16.5)], BLUE[1])
        + poly([(6, 24), (42, 24), (42, 31.5), (6, 31.5)], BLUE[0])
        + path("M6 9 H42 V39 H6 Z M6 16.5 H42 M6 24 H42 M6 31.5 H42 M18 9 V39 M30 9 V39", STROKE, 1.6)
    )
