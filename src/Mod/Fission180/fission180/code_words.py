# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every word of the Code step's language, in one table (spec: docs/fission180/dev/briefs/track-g.md).

The interpreter (code_lang.py) calls by this table: the names, the order, the kinds and the start
values of the arguments come from here. The dialog's help panel and the AI connector's help topic are
printed from it too, so neither can tell of a word that is not there, or keep quiet about one that is.
What a word does is in code_shapes.py (shapes) and code_lang.py (numbers, lists, texts).

An argument is "name:kind" or "name:kind=start value". The kinds:

  length      a number in the program's unit        size      a length above zero
  number      any number                            count     a whole number from 1 up
  angle       degrees                               truth     True or False
  text        words in quotes                       any       whatever it is
  point       (x, y) or (x, y, z)                   points    a list of points (arc(...) between them)
  axis        "x", "y", "z" or a direction (x, y, z)
  edges       words that choose edges or faces ("top", "upright", "round z=10")
  solid, flat, path, shape, shapes: what a word before made (shapes: a list of them)

Pure Python: no FreeCAD, no Qt.
"""

import ast

LANGUAGE = 2  # goes up when a program could mean another part than before (code_step's key)


# what a call starts with (Word.call)
CALLS = {
    "param": 'param("width", 60, "mm")', "units": 'units("in")', "body": 'body("Body1")', "sketch": 'sketch("Sketch1")',
    "print": "print(width)", "stop": 'stop("Too thin.")',
    "cone": "cone(20, 10, 10)", "torus": "torus(30, 5)", "slot": "slot(30, 10)", "regular_polygon":
    "regular_polygon(6, 10, flats=True)", "helix": "helix(20, 5, 30)", "thread": 'thread("M6", 12)',
    "screw_hole": 'screw_hole("M4", 6, head="flat")', "nut_pocket": 'nut_pocket("M4")', "snap": "snap(12, 6)",
    "arc": "arc((5, 5), (10, 0))",
    "move": ".move(x=10)", "scale": ".scale(1.5)", "repeat": ".repeat(4, x=10)", "offset": ".offset(1)",
    "thicken": ".thicken(3)", "fillet": '.fillet(2, "top")', "chamfer": '.chamfer(1, "top")',
    "shell": '.shell(2, open="top")', "repeat_round": ".repeat_round(6)",
}
START = {
    "text": '"name"', "any": "10", "size": "10", "length": "10", "angle": "45", "number": "2", "count": "4",
    "solid": "part", "shapes": "[a, b]", "path": "path", "point": "(10, 0)", "axis": '"z"',
    "points": "[(0, 0), (20, 0), (20, 10)]",
}


class Arg:
    def __init__(self, name, kind, start, needed):
        self.name, self.kind, self.start, self.needed = name, kind, start, needed

    def shown(self):
        return self.name if self.needed else "%s=%s" % (self.name, _shown(self.start))


def _shown(value):
    return '"%s"' % value if isinstance(value, str) else str(value)


class Word:
    """One word: a function (box) or a method of a shape (.extrude, `of` says of which kinds)."""

    def __init__(self, group, name, args, makes, help, of=(), rest=""):
        self.group, self.name, self.makes, self.help = group, name, makes, help
        self.of, self.rest = tuple(of), rest  # rest: the kind of "as many as you like"
        self.args = [_arg(text) for text in _pieces(args)]

    def signature(self):
        shown = [a.shown() for a in self.args]
        if self.rest:
            shown.append("...")
        return "%s%s(%s)" % ("." if self.of else "", self.name, ", ".join(shown))

    def call(self):
        """A call to start from: ".fillet(2, "top")"."""
        if self.name in CALLS:
            return CALLS[self.name]
        shown = [START.get(a.kind, "0") for a in self.args if a.needed]
        return "%s%s(%s)" % ("." if self.of else "", self.name, ", ".join(shown))


def _pieces(text):
    """The arguments of a signature: split at the commas that are not in brackets or quotes."""
    found, now, depth, quote = [], "", 0, False
    for char in text:
        if char == '"':
            quote = not quote
        elif not quote and char in "([":
            depth += 1
        elif not quote and char in ")]":
            depth -= 1
        if char == "," and not depth and not quote:
            found.append(now.strip())
            now = ""
        else:
            now += char
    if now.strip():
        found.append(now.strip())
    return found


def _arg(text):
    name, rest = text.split(":", 1)
    kind, equals, start = rest.partition("=")
    return Arg(name.strip(), kind.strip(), ast.literal_eval(start) if equals else None, not equals)


SOLID, FLAT, PATH = "solid", "flat", "path"
ANY = (SOLID, FLAT, PATH)

PROGRAM = "The program"
DESIGN = "The design (as it is just before this step)"
SOLIDS = "Solids"
SMALL = "Threads, screws, nuts, gears, snaps"
FLATS = "Flat shapes (they lie on z = 0)"
PATHS = "Paths"
RAISE = "From flat to solid"
JOIN = "Join and cut"
PLACE = "Place and repeat"
EDGES = "Edges and walls"
MEASURE = "Measure"
MATHS = "Numbers and lists"

FUNCTIONS = [
    Word(PROGRAM, "param", 'name:text, value:any, unit:text="", min:any=None, max:any=None, choices:any=None, '
         'note:text=""', "number",
         'A value that can be changed without touching the code: param("width", 60, "mm"). Units: mm, cm, m, in, ft, '
         "deg; leave the unit out for a count. True or False gives a tick box, a text a text box"),
    Word(PROGRAM, "units", "name:text", "",
         'The unit of every bare number below it: "mm" (also without this line), "cm", "m", "in" or "ft"'),
    Word(PROGRAM, "make", "shape:solid", "",
         "This is the part. Used more than once, the pieces are joined"),
    Word(PROGRAM, "print", "", "", "Shows values below the code, to look for a mistake", rest="any"),
    Word(PROGRAM, "stop", "why:text", "", "Ends the program with this message as its error"),
    # the design
    Word(DESIGN, "body", "name:text", SOLID,
         'A body of the design, where it stands: body("Lid").size(), or cut it, join it, measure it. The body itself stays '
         "as it is. When it changes, the program runs again"),
    Word(DESIGN, "sketch", "name:text, flat:truth=False", "a flat shape",
         "The area a sketch encloses, where it was drawn: .extrude goes along its normal. flat: laid on z = 0, in the "
         "sketch's own x and y. A sketch of one open line is a path"),
    # solids
    Word(SOLIDS, "box", "width:size, depth:size, height:size", SOLID,
         "A block along x, y and z: centred on the z axis, standing on z = 0"),
    Word(SOLIDS, "cylinder", "diameter:size, height:size", SOLID, "A round bar on the z axis, standing on z = 0"),
    Word(SOLIDS, "cone", "bottom:length, top:length, height:size", SOLID,
         "Like a cylinder, with a diameter at the bottom and one at the top (0: a point)"),
    Word(SOLIDS, "sphere", "diameter:size", SOLID, "A ball round (0, 0, 0)"),
    Word(SOLIDS, "torus", "diameter:size, thickness:size", SOLID,
         "A ring round (0, 0, 0), lying flat: diameter of its middle line, thickness of the ring"),
    # threads and their like (code_parts.py)
    Word(SMALL, "thread", "size:text, length:size, inside:truth=False, room:length=0, left:truth=False", SOLID,
         'A threaded rod on z = 0, real threads. Sizes: "M6", "M6x0.75", "1/4-20". inside=True: what is cut '
         "away for a tapped hole. room: play for printing, 0.1 mm on both parts is a good start"),
    Word(SMALL, "screw_hole", 'size:text, depth:size, head:text="", fit:text="normal"', SOLID,
         "To cut away: a screw's way through, z = 0 up to the depth, its head sunk in at the top. Heads: "
         '"flat", "socket", "button", "hex", "pan", "low", "cheese", "flange", or none. fit: "close", "normal", "loose"'),
    Word(SMALL, "nut_pocket", "size:text, depth:size=None, room:length=None", SOLID,
         "To cut away: the place of a hexagon nut, standing on z = 0, a corner on the x axis. depth: as deep as the nut is "
         "high; room: 0.1 mm wider all round"),
    Word(SMALL, "gear", "teeth:count, module:number, inside:truth=False, room:length=0, angle:angle=20", FLAT,
         "The outline of a gear, flat: .extrude(8), or .extrude(8, twist=15) for slanted teeth. module: the size of a tooth, "
         "in mm always; the diameter is teeth x module. inside=True: "
         "what is cut out of a ring for teeth inside. room: how much thinner each tooth is"),
    Word(SMALL, "snap", "length:size, width:size, thick:size=None, catch:size=None, inside:truth=False, room:length=None",
         SOLID, "A springy arm on z = 0, behind x = 0, its hook at the top along x. thick: a sixth of the length; catch, how far the "
         "hook reaches: half of thick. inside=True: the pocket it snaps into, room "
         "(0.1 mm) wider"),
    # flat shapes
    Word(FLATS, "rectangle", "width:size, depth:size, round:length=0", FLAT, "Centred; round: radius of its corners"),
    Word(FLATS, "circle", "diameter:size", FLAT, "Centred"),
    Word(FLATS, "ellipse", "width:size, depth:size", FLAT, "Centred"),
    Word(FLATS, "slot", "length:size, width:size", FLAT, "A strip along x with round ends, centred; length over all"),
    Word(FLATS, "regular_polygon", "sides:count, diameter:size, flats:truth=False", FLAT,
         "All sides alike, centred, a corner on the x axis. diameter: over the corners, or with flats=True from side "
         "to side (6 sides: a wrench size)"),
    Word(FLATS, "polygon", "points:points, round:length=0, smooth:truth=False", FLAT,
         "The outline through these points [(x, y), ...], closed by itself. round: radius of its corners; smooth: a "
         "curve through the points"),
    Word(FLATS, "text", 'words:text, size:size=10, font:text="plain", bold:truth=False', FLAT,
         'Letters, size: height of a capital, from (0, 0) to the right. Fonts: "plain", "tech"'),
    # paths
    Word(PATHS, "line", "points:points, round:length=0, smooth:truth=False", PATH,
         "A path through points (x, y) or (x, y, z). round: radius of its corners. It closes when the last point is the "
         "first one"),
    Word(PATHS, "arc", "through:point, to:point", "arc",
         "Only between the points of line and polygon: an arc from the point before, through one point, to another"),
    Word(PATHS, "helix", "diameter:size, pitch:size, height:size, top:length=None, left:truth=False", PATH,
         "A coil's path, from (diameter / 2, 0, 0) up. top: its diameter at the top end"),
    # flat to solid
    Word(RAISE, "loft", "shapes:shapes, straight:truth=False", SOLID,
         "A solid through flat shapes at different heights (move them up first). straight: with flat sides between them"),
    # join and cut
    Word(JOIN, "union", "shapes:shapes", "shape", "One shape of all in the list; the same as a + b + c"),
    Word(JOIN, "intersection", "shapes:shapes", "shape", "Only what all of them have in common; the same as a & b"),
]

METHODS = [
    # flat to solid
    Word(RAISE, "extrude", "height:length, taper:angle=0, twist:angle=0, both:truth=False", SOLID,
         "Pulls it straight up (a negative height: down). taper: the sides lean out (+) or in (-); twist: turned that "
         "much on the way up; both: half up, half down", of=(FLAT,)),
    Word(RAISE, "revolve", "angle:angle=360", SOLID,
         "Turned round the z axis like on a lathe. In the flat shape x is the distance from the axis, y the height",
         of=(FLAT,)),
    Word(RAISE, "sweep", "path:path", SOLID,
         "Pushed along a path, stood across its start by itself: (0, 0) on the path, y up, x to the right seen along it. On "
         "a helix x points away from the axis and y along it (keep it lower than the pitch). On a path that starts straight "
         "up x and y stay x and y",
         of=(FLAT,)),
    Word(FLATS, "offset", "distance:length, round:truth=False", FLAT,
         "Bigger all round (+) or smaller (-). round: new corners become arcs", of=(FLAT,)),
    Word(PATHS, "thicken", "width:size", FLAT, "A flat strip of this width along a flat path, with round ends",
         of=(PATH,)),
    # place and repeat
    Word(PLACE, "move", "x:length=0, y:length=0, z:length=0", "the same", "Moved that far", of=ANY),
    Word(PLACE, "turn", 'angle:angle, axis:axis="z", about:point=(0, 0, 0)', "the same",
         "Turned round an axis through a point (right-handed: +90 about z takes x to y)", of=ANY),
    Word(PLACE, "mirror", "axis:axis, at:length=0", "the same",
         'Its mirror image: "x" swaps left and right. The shape itself is not kept: shape + shape.mirror("x")', of=ANY),
    Word(PLACE, "scale", "x:number, y:number=None, z:number=None", "the same",
         "Bigger or smaller from (0, 0, 0); one number for all three directions", of=ANY),
    Word(PLACE, "repeat", "count:count, x:length=0, y:length=0, z:length=0", "the same",
         "In a row: count of them with the first, each that far from the one before", of=(SOLID, FLAT)),
    Word(PLACE, "repeat_round", 'count:count, angle:angle=360, axis:axis="z", about:point=(0, 0, 0)', "the same",
         "In a circle: count of them with the first, spread over the angle", of=(SOLID, FLAT)),
    # edges
    Word(EDGES, "fillet", 'radius:size, edges:edges="all", near:point=None', SOLID, "Rounds edges", of=(SOLID,)),
    Word(EDGES, "chamfer", 'size:size, edges:edges="all", near:point=None', SOLID, "Cuts edges off at 45 degrees",
         of=(SOLID,)),
    Word(EDGES, "shell", 'wall:size, open:edges="", near:point=None', SOLID,
         'Hollow, with walls inside the shape. open: the faces to leave out ("top"); none: closed all round',
         of=(SOLID,)),
    # measure
    Word(MEASURE, "size", "", "(x, y, z)", "How big it is", of=ANY),
    Word(MEASURE, "low", "", "(x, y, z)", "The lowest x, y and z it reaches", of=ANY),
    Word(MEASURE, "high", "", "(x, y, z)", "The highest x, y and z it reaches", of=ANY),
    Word(MEASURE, "center", "", "(x, y, z)", "The middle between low and high", of=ANY),
    Word(MEASURE, "volume", "", "number", "", of=(SOLID,)),
    Word(MEASURE, "area", "", "number", "Of a solid: all its faces", of=(SOLID, FLAT)),
    Word(MEASURE, "length", "", "number", "", of=(PATH,)),
]

# numbers, lists and texts: what the names say in Python, angles in degrees
PLAIN = (
    "abs min max sum round int float str len list range sorted reversed enumerate zip any all "
    "sqrt floor ceil sin cos tan asin acos atan atan2 hypot"
).split()
CONSTANTS = {"pi": 3.141592653589793}
LIST_METHODS = ("append", "extend", "insert", "pop", "index")
DICT_METHODS = ("keys", "values", "items", "get")
TEXT_METHODS = ("upper", "lower", "join", "split")

# The words that choose edges and faces, for the help and for the message when one is not known.
SIDES = {"top": (2, 1), "bottom": (2, -1), "right": (0, 1), "left": (0, -1), "back": (1, 1), "front": (1, -1)}
EDGE_WORDS = [
    ("all", "every edge"),
    ("top, bottom, left, right, front, back", "wholly on that side of the shape (front: the lowest y)"),
    ("upright, level", "straight up; or all at one height"),
    ("along x (y, z)", "straight, in that direction"),
    ("straight, round, curved", "lines; circles and their arcs (a face: a cylinder); all that is not straight"),
    ("outside, inside", "edges that stick out; edges in a corner between two walls"),
    ("z=10, x>5, y<0", "wholly there (any of x, y, z; =, <, >)"),
    ("not", "turns the next word round"),
]
EDGE_RULE = (
    'Words after each other must all fit ("top round": the round edges on top); a comma means or ("top, bottom"). '
    "near=(x, y, z) takes only the nearest one of those that fit."
)

# What people and AIs write from habit (other CAD languages, Python): what it is called here. A word that means one
# thing only is taken as it is (EDGE_ALIKE); for the rest the message says what to write.
_ROUND = "sizes of round things are diameters here: %s"
INSTEAD = {
    "cube": "Write box(width, depth, height)", "radians": "Angles are in degrees here: leave radians(...) out",
    "degrees": "Angles are in degrees here already: leave degrees(...) out", "pow": "Write a ** b",
    "divmod": "Write a // b and a % b", "prism": "Write regular_polygon(6, 10).extrude(5)",
    "pyramid": "Write loft([rectangle(20, 20), rectangle(1, 1).move(z=15)]), or cone(20, 0, 15)",
    "hull": "There is no hull here. A polygon round all of it, or loft([...]), often does the same",
    "minkowski": "There is no minkowski here. Round the edges with .fillet(2), or make a flat shape bigger with .offset(2)",
    "hole": "A hole is cut out: part - cylinder(4, 10), or for a screw part - screw_hole(\"M4\", 10)", "import_stl": "There are no files here",
    "difference": "Write a - b", "cut": "Write a - b", "subtract": "Write a - b", "translate": "Write part.move(x=10)",
    "rotate": 'Write part.turn(45, "z"), one axis at a time', "intersect": "Write a & b",
    "linear_extrude": "Write shape.extrude(10)", "rotate_extrude": "Write shape.revolve()", "square": "Write rectangle(10, 10)",
}
INSTEAD_OF = {
    "union": "Write a + b", "fuse": "Write a + b", "add": "Write a + b", "join": "Write a + b",
    "cut": "Write a - b", "difference": "Write a - b", "subtract": "Write a - b", "intersect": "Write a & b",
    "intersection": "Write a & b", "common": "Write a & b", "translate": "Write .move(x=10)",
    "translated": "Write .move(x=10)", "rotate": 'Write .turn(45, "z"), one axis at a time',
    "rotated": 'Write .turn(45, "z"), one axis at a time', "hole": "A hole is cut out: part - cylinder(4, 10)",
    "color": "A part gets its colour in the design (Appearance), not here",
    "copy": "It is not needed: a shape never changes, part.move(z=5) gives a new one", "round": "Write .fillet(2)",
    "bevel": "Write .chamfer(1)", "rounded": "Write .fillet(2)", "pattern": "Write .repeat(4, x=10)",
    "width": "Write .size()[0]", "depth": "Write .size()[1]", "height": "Write .size()[2]",
    "bounding_box": "Write .size(), .low() or .high()", "bbox": "Write .size(), .low() or .high()",
}
INSTEAD_ARG = {
    "r": _ROUND % "write the diameter, 2 * the radius", "radius": _ROUND % "write the diameter, 2 * the radius",
    "d": _ROUND % "write diameter=", "h": "write height=", "center": "shapes stand centred on z = 0; .move(z=...) shifts them",
    "centered": "shapes stand centred on z = 0; .move(z=...) shifts them", "amount": "write height=", "length": "write height=",
}
EDGE_ALIKE = {"vertical": "upright", "horizontal": "level", "edges": "", "edge": "", "faces": "", "face": ""}

BY_NAME = {word.name: word for word in FUNCTIONS}
METHOD_OF = {word.name: word for word in METHODS}

RULES = (
    "It looks like Python and is a small language of its own: variables, + - * / // % **, comparisons, if, for, while, "
    "def with return, lists, dicts, comprehensions and f\"{x:.2f}\". No import, no classes, no files.",
    "Lengths are in mm unless the program says units(\"in\"); angles are in degrees, in sin and cos too. Sizes of round "
    "things are diameters.",
    "a + b joins, a - b cuts, a & b keeps what both have. A shape never changes: part.move(z=5) gives a new one, so "
    "write part = part.move(z=5).",
    "The program ends with make(part): one solid in one piece (a program that only cuts or joins may make several).",
)


def groups():
    """[(group, [words])] in the order of the tables."""
    found = {}
    for word in FUNCTIONS + METHODS:
        found.setdefault(word.group, []).append(word)
    order = (PROGRAM, DESIGN, SOLIDS, SMALL, FLATS, PATHS, RAISE, JOIN, PLACE, EDGES, MEASURE)
    return [(name, found[name]) for name in order]


def help_text():
    """The whole language on one page, plain text (Markdown): for the AI connector's help topic."""
    out = ["# The Code step's language", ""]
    out += ["- " + rule for rule in RULES]
    for name, words in groups():
        out += ["", "## " + name]
        for word in words:
            line = "- `%s`" % word.signature()
            if word.of and set(word.of) != set(ANY) and word.group in (PLACE, MEASURE, RAISE):
                line += " (of a %s)" % " or ".join(word.of)
            out.append(line + (": " + word.help if word.help else ""))
    out += ["", "## Which edges, which faces"]
    out += ["- `%s`: %s" % pair for pair in EDGE_WORDS]
    out += ["", EDGE_RULE, "", "## " + MATHS, ""]
    out.append("%s, pi; lists: %s; dicts: %s; texts: %s." % (
        ", ".join(PLAIN), ", ".join("." + m for m in LIST_METHODS), ", ".join("." + m for m in DICT_METHODS),
        ", ".join("." + m for m in TEXT_METHODS)))
    return "\n".join(out) + "\n"
