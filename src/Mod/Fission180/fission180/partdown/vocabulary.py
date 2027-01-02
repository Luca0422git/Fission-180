# SPDX-License-Identifier: LGPL-2.1-or-later
"""Partdown's vocabulary: which shapes, features, options and names of faces there are, and what
stands in each option. Pure data; evaluate.py reads the values, plan.py makes the steps."""

from ..i18n import tr

# no-tr: begin
# ---- options: how each is read (evaluate.Reader.read_<kind>)
OPTION_KINDS = {
    "above": "plane",
    "across": "plane",
    "along": "path",
    "angle": "angle",
    "at": "num",
    "axis": "axis",
    "back": "curves",
    "bend": "num",
    "below": "plane",
    "between": "face_sets",
    "both": "yes",
    "bulge": "ratio",
    "by": "num",
    "corner": "num",
    "count": "count",
    "counterbore_d": "num",
    "counterbore_depth": "num",
    "countersink_angle": "angle",
    "countersink_d": "num",
    "d": "num",
    "depth": "num",
    "detail": "num",
    "down": "yes",
    "draft": "angle",
    "except": "face_values",
    "flat": "yes",
    "flush": "yes",
    "from": "num",
    "full": "faces",
    "gap": "num",
    "guide": "points",
    "guides": "curves",
    "half": "count",
    "hand": "word:left right",
    "height": "num",
    "inset": "nums",
    "inside": "word:round",
    "length": "num",
    "match": "word:curvature tangent",
    "miter": "angles",
    "near": "point",
    "open": "faces",
    "origin": "origin",
    "outside": "yes",
    "pitch": "pitch",
    "point": "angle",
    "r": "num",
    "radius": "num",
    "relief": "num",
    "root": "num",
    "run_on": "yes",
    "scale": "ratios",
    "side": "word:outside inside both",
    "simplify": "num",
    "solid": "count",
    "step": "angle",
    "stitch": "num",
    "surface": "curves",
    "thick": "num",
    "thickness": "num",
    "thread": "string",
    "thread_depth": "num",
    "to": "faces",
    "toward": "way",
    "unit": "string",
    "named": "string",
    "upright": "pieces",
    "wall": "num",
    "wider": "nums",
    "width": "num",
    "within": "sketch",
    "wrap": "faces",
}

SOURCE = "gap origin scale solid named unit simplify stitch thick side"
LOFT = "wall guides leave arrive from to"
PATH = "d wall bend guide to open"

# feature: (its first values, "name:kind" and "?" when it may be left out; its options;
#           {option: another kind than OPTION_KINDS says})
FEATURES = {
    "extrude": ("sketch:sketch height:num?", "down both from to draft upright wrap", {}),
    "cut": (
        "sketch:sketch?",
        "depth down both from to draft upright outside wrap axis at angle import above below loft along"
        " skin back sew surface toward where detail d bend wall guide guides leave arrive " + SOURCE,
        {
            "import": "source",
            "loft": "sketches",
            "skin": "curves",
            "sew": "surfaces",
            "where": "nothing",
            "leave": "direction",
            "arrive": "direction",
        },
    ),
    "import": ("import:source", SOURCE, {}),
    "hole": (
        "on:place_to_drill",
        "at d thread depth draft point counterbore_d counterbore_depth countersink_d countersink_angle"
        " thread_depth",
        {"at": "spots"},
    ),
    "fillet": ("edges:edges? size:nums?", "at along run_on between full r near", {"at": "points"}),
    "chamfer": ("edges:edges size:nums", "along angle run_on", {"along": "faces"}),
    "offset": ("faces:faces", "by within down both", {}),
    "shell": ("", "open wall inside except", {}),
    "revolve": ("sketch:sketch", "axis at angle down both", {}),
    "repeat": ("of:steps", "count by at", {"by": "point", "at": "points"}),
    "spin": ("of:steps", "count about step", {"about": "axis"}),
    "mirror": ("of:steps", "across", {}),
    "split": ("", "by half surface toward", {"by": "plane"}),
    "lip": ("face:faces", "along width height", {"along": "faces"}),
    "rib": ("points:flats", "on thickness toward", {"on": "plane", "toward": "flat_way"}),
    "fill": ("faces:faces", "match bulge", {}),
    "draft": ("faces:faces", "angle from both", {"from": "plane_or_faces"}),
    "thread": ("faces:faces", "pitch length from depth angle root hand", {"from": "faces"}),
    "loft": (
        "sketches:sketches",
        LOFT,
        {"leave": "direction", "arrive": "direction", "from": "point", "to": "point"},
    ),
    "tube": ("", "along " + PATH, {}),
    "sweep": ("sketch:sketch", "along " + PATH, {"to": "sketch", "open": "word:both start end"}),
    "skin": ("curves:curves", "thick back side", {}),
    "sew": ("surfaces:surfaces", "", {}),
    "thicken": ("faces:faces thickness:num", "side", {}),
    "flange": (
        "face:faces length:num?",
        "angle flat radius flush corner inset wider miter at width relief",
        {"at": "point", "flat": "yes_or_num"},
    ),
    "move": ("faces:faces?", "by to between", {"by": "point", "between": "bounds", "to": "target"}),
    "delete": ("faces:faces", "", {}),
}
# These make a triangle mesh in the language too: nothing with faces can come of them.
# no-tr: end
MESH_FEATURES = {"sculpt": tr("It makes a free shape as a triangle mesh.")}
# no-tr: begin
# Words that a line cannot use as a feature, but that people write.
OTHER_WORDS = {"pattern": "repeat", "round": "fillet", "bevel": "chamfer", "pocket": "cut", "pad": "extrude"}
OTHER_WORDS.update({"drill": "hole", "bore": "hole", "union": "extrude", "subtract": "cut"})
OTHER_WORDS.update({"lathe": "revolve", "pipe": "tube", "hollow": "shell"})

# ---- faces
SIDES = "top bottom left right front back".split()
FACE_WORDS = {
    "extrude": "start end sides side",
    "revolve": "start end sides side",
    "loft": "start end sides side",
    "tube": "start end sides side",
    "sweep": "start end sides side",
    "flange": "start end sides side bend relief",
    "skin": "start end sides side",
    "sew": "start end sides side",
    "cut": "floor walls wall start end sides side",
    "hole": "wall floor counterbore_wall counterbore_floor countersink",
    "shell": "floor walls",
    "split": "floor",
}
WITH_PIECE = {"side", "wall"}  # wall(edge[1]) names one of them
EDGE_WORDS = "vertical horizontal straight circular convex concave".split()

# ---- sketch shapes: (their first values, their options)
SHAPES = {
    "rect": ("width:num height:num", "center:flat corner:nums turn:angle"),
    "circle": ("", "d:num r:num center:flat"),
    "slot": ("", "from:flat to:flat width:num end_width:num"),
    "polygon": ("points:flats", "corner:nums"),
    "ngon": ("count:count", "across:num center:flat turn:angle"),
    "path": ("", ""),
    "ellipse": ("width:num height:num", "center:flat turn:angle"),
    "spline": ("points:flats", ""),
    "stroke": ("", ""),
    "gear": (
        "count:count",
        "module:num pressure_angle:angle backlash:num turn:angle arcs:yes shift:ratio cone:angle inside:yes",
    ),
    "text": ("text:string", "height:num font:word at:flat align:word italic:yes stroke:num"),
    "import": (
        "file:string",
        "width:num height:num scale:ratio at:flat layer:string color:string lines:yes unit:string",
    ),
    "outline": ("", ""),
}
SHAPE_CHANGES = {
    "move": "by:flat",
    "turn": "angle:angle",
    "mirror": "across:word at:num",
    "offset": "by:num",
    "round": "by:num",
    "repeat": "at:spots",
    "spin": "count:count step:angle",
}
PATH_PIECES = ("line", "arc", "spline")
CONSTRAINTS = (
    "length distance angle radius horizontal vertical parallel perpendicular tangent equal on midpoint symmetric"
).split()

# ---- places: name: (x, y, z of the plane; +1 or -1 along which axis it moves)
PLANES = {
    "xy": ([1, 0, 0], [0, 1, 0], [0, 0, 1]),
    "xz": ([1, 0, 0], [0, 0, 1], [0, -1, 0]),
    "yz": ([0, 1, 0], [0, 0, 1], [1, 0, 0]),
}
# A face that looks this way has this x (also taken for a frame that states none).
X_OF_FACE = {
    (0, 0, 1): [1, 0, 0],
    (0, 0, -1): [1, 0, 0],
    (0, -1, 0): [1, 0, 0],
    (0, 1, 0): [-1, 0, 0],
    (1, 0, 0): [0, 1, 0],
    (-1, 0, 0): [0, -1, 0],
}

# ---- assemblies: joint: the motions it has
JOINTS = {
    "fixed": (),
    "revolute": ("turn",),
    "prismatic": ("z",),
    "ball": ("lean",),
    "cylindrical": ("turn", "z"),
    "pin_slot": ("turn", "x"),
    "planar": ("turn", "x", "y"),
    "parallel": ("turn", "x", "y", "z"),
}
JOINT_OPTIONS = {
    "same_way": "yes",
    "limit": "range",
    "limit_x": "range",
    "limit_y": "range",
    "limit_z": "range",
    "at": "num",
    "at_x": "num",
    "at_y": "num",
    "at_z": "num",
    "pitch": "pitch",
    "twist": "yes",
    "free": "yes",
    "follows": "word",
    "ratio": "ratio",
    "per_turn": "pitch",
    "motor": "word",
    "offset_a": "nothing",
    "offset_b": "nothing",
}
MADE_BY = (
    "print machine mill turn laser waterjet plasma cnc_router router saw shear cut carve bend fold spin stamp"
    " form forge thermoform mold injection_mold cast layup weld braze solder glue sew papercraft heat_treat"
    " drill thread grind engrave coat"
).split()
# no-tr: end
