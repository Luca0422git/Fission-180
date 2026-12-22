# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is in exchange/ezdxf_layers.dxf, worked out by hand (inches): layer -> (left, bottom, right,
top of its curves, how many). Mirror in AutoCAD leaves an extrusion direction of (0, 0, -1), which
turns X round. Used by test_dxf_read_core and real_files_check."""

SIZES = {
    "line": ((1, 2, 5, 9), 1),
    "circle mirrored": ((-13, 2, -7, 8), 1),
    "arc mirrored": ((-13, 5, -10, 8), 1),  # its quarter from 0 to 90 degrees, right to left
    # 10 to the side, then half a circle of radius 2 to the outside
    "polyline mirrored": ((-22, 5, -10, 9), 2),
    "old polyline": ((10, 5, 20, 9), 3),
    "ellipse": ((4, 2, 16, 8), 1),
    "spline": ((0, 0, 4, 2.25), 1),  # a cubic's middle: (0 + 3*3 + 3*3 + 0) / 8
    # PART: a line 4 long from its base point, a circle r 1 at (2, 5) from it
    "block": ((10, 20, 14, 26), 2),
    "block mirrored": ((-14, 20, -10, 26), 2),
    "block scaled": ((2, 20, 10, 38), 2),  # x -2: 8 to the left; y 3: the circle's top 6 * 3
    "block turned": ((-6, 0, 0, 4), 2),
    "block without a name": ((10, 20, 14, 23), 1),
    "block array": ((10, 20, 34, 30), 6),  # 3 columns 10 apart, 2 rows 7 apart
    "block in a block": ((11, 21, 15, 27), 2),
    "circle of the block": ((9, 19, 11, 21), 1),
}
