# SPDX-License-Identifier: LGPL-2.1-or-later
"""The AI tools of the ELECTRONICS workspace (docs/fission180/electronics.md): few and strong ones. A schematic and a
board are changed by lists of operations, one undo step for a call, all of them or none. The work is in
fission180/ai/actions/electronics_actions.py, on the code the editors use (fission180/ecad/, electronics*.py). Pure Python
(the MCP server imports it)."""

from .kit import array, boolean, enum, integer, number, numbers, obj, positive, schema, string
from .registry import define, example

XY = "[x, y] mm"
SHOWS = ("parts", "nets", "pins", "board", "routing", "rules", "sheets")

# What each operation needs and may have besides: {do: (needed, further ones)}. "a|b": one of those is needed.
SCHEMATIC = {
    "place": (("part",), ("ref", "value", "nets", "at", "angle", "mirror", "unit", "sheet", "footprint", "fields")),
    "connect": (("pins",), ("net", "how")),
    "disconnect": (("pins|net",), ()),
    "no_connect": (("pins|refs",), ()),
    "wire": (("points",), ("sheet",)),
    "label": (("net", "pins|at"), ("kind", "sheet")),
    "name_net": (("net", "name"), ()),
    "move": (("refs", "at|by|angle|mirror"), ()),
    "set": (("refs", "value|footprint|name|fields|fitted"), ()),
    "delete": (("refs|net|at|sheet",), ()),
    "sheet": (("name",), ("sheet",)),
    "arrange": ((), ("sheet",)),
    "number": ((), ()),
    "text": (("text", "at"), ("sheet",)),
    "swap": (("pins",), ()),
    "replace": (("refs", "part"), ()),
    "bus": (("points", "net"), ("sheet",)),
    "breakout": (("refs|at",), ("sheet",)),
    "draw": (("shape", "points"), ("sheet",)),
    "miter": (("at",), ("sheet",)),
    "split": (("points",), ("sheet",)),
    "optimize": ((), ("sheet",)),
}
BOARD = {
    "outline": (("size|points|diameter",), ("at", "radius")),
    "cutout": (("size|points|diameter",), ("at", "radius")),
    "hole": (("at", "diameter"), ("pad", "net")),
    "layers": (("count|thickness",), ()),
    "arrange": ((), ("refs",)),
    "place": (("refs", "at|by|angle|side"), ()),
    "lock": (("refs|nets|everything",), ("on",)),
    "route": (("net|from|points",), ("to", "layer", "width")),
    "route_pair": (("from", "to"), ("layer", "points")),
    "fanout": (("refs|net",), ()),
    "autoroute": ((), ("nets",)),
    "via": (("at",), ("net", "diameter", "drill")),
    "pour": (("net",), ("layers", "points", "clearance", "connect", "rank")),
    "keepout": (("points",), ("layers",)),
    "unroute": (("net|nets|at|everything",), ()),
    "rules": (("clearance|width|edge|annular|via|drill",), ()),
    "net_class": (("name",), ("nets", "clearance", "width", "via", "drill")),
    "text": (("text", "at"), ("layer", "height", "angle")),
    "delete": (("refs|at",), ()),
    "replace": (("refs", "footprint"), ()),
    "dimension": (("points", "at"), ("way", "layer")),
    "draw": (("shape", "points"), ("layer", "width", "fill")),
    "slice": (("points",), ("width", "layers")),
    "split": (("at",), ()),
    "miter": (("at",), ("radius", "way")),
    "optimize": ((), ("nets",)),
    "stitch": (("net",), ("pitch", "diameter", "drill")),
}
SHAPE = enum(("line", "rect", "circle", "arc", "poly"), "circle: middle, a point on it; arc: start, on it, end")

PART = {
    "copy": (("part", "name"), ()),
    "variant": (("part", "name"), ()),
    "rename": (("part", "name"), ()),
    "delete": (("part",), ()),
    "set": (("part", "description|category|value|prefix|datasheet|checked_with|license|source|fields"), ()),
    "pins": (("part", "pins"), ("keep",)),
    "package": (("part", "package|footprint"), ()),
    "pads": (("part", "pads"), ("replace",)),
    "outline": (("part", "size"), ("courtyard",)),
    "draw_symbol": (("part", "shape|text", "points"), ("replace",)),
    "draw_footprint": (("part", "shape|text", "points"), ("replace",)),
    "connect": (("part", "pads|by_name"), ()),
    "model": (("part", "file|body|none|at|turn"), ()),
    "spice": (("part", "device"), ("pins", "model", "card")),
    "update": ((), ("parts",)),
}


def check_operations(table, args, problems):
    """Each operation has what it needs and nothing that means nothing to it."""
    for n, one in enumerate(args.get("ops") or ()):
        what = one.get("do")
        if what not in table:
            continue
        needed, further = table[what]
        where = "ops[%d] (%s)" % (n, what)
        for group in needed:
            if not any(key in one for key in group.split("|")):
                problems.append("%s needs %s" % (where, group.replace("|", " or ")))
        known = {key for group in needed for key in group.split("|")} | set(further)
        extra = [key for key in one if key not in known and key != "do"]
        if extra:
            takes = ", ".join(sorted(known)) or "nothing more"
            problems.append("%s does not take %s (it takes %s)" % (where, ", ".join(extra), takes))


def _pins(items, where, problems):
    for name in items or ():
        if isinstance(name, str) and "." not in name:
            problems.append('%s: "%s" is no pin: write part.pin, "R1.1" or "U1.VCC"' % (where, name))


def _extra_schematic(args, problems):
    check_operations(SCHEMATIC, args, problems)
    for n, one in enumerate(args.get("ops") or ()):
        where = "ops[%d]" % n
        _pins(one.get("pins"), where, problems)
        if one.get("do") == "connect" and len(one.get("pins") or ()) < 2 and "net" not in one:
            problems.append("%s: connect joins two pins or more, or gives one pin a net" % where)
        if one.get("angle", 0) % 90:
            problems.append("%s: angle is 0, 90, 180 or 270" % where)
        if len(one.get("refs") or ()) > 1 and ("at" in one or "name" in one):
            problems.append("%s: at and name are for one part: one entry in refs" % where)
        nets = one.get("nets")
        if nets is not None and not all(isinstance(v, str) and v.strip() for v in nets.values()):
            problems.append('%s: nets is {pin: net name}, like {"1": "+5V", "2": "LED_A"}' % where)


def _extra_board(args, problems):
    check_operations(BOARD, args, problems)
    for n, one in enumerate(args.get("ops") or ()):
        where, what = "ops[%d]" % n, one.get("do")
        if what in ("outline", "cutout") and sum(key in one for key in ("size", "points", "diameter")) > 1:
            problems.append("%s: give one of size, points and diameter" % where)
        if what == "place" and len(one.get("refs") or ()) > 1 and "at" in one:
            problems.append("%s: at is for one part: one entry in refs (by moves several)" % where)
        if what in ("dimension", "slice") and len(one.get("points") or ()) not in (0, 2):
            problems.append("%s: %s goes from one point to another: two points" % (where, what))
        if one.get("way") in {"dimension": ("round",), "miter": ("parallel", "horizontal", "vertical")}.get(what, ()):
            problems.append("%s: way %s does not go with %s" % (where, one["way"], what))
        if what in ("route", "route_pair"):
            _pins([one[k] for k in ("from", "to") if k in one], where, problems)
            if what == "route" and "points" not in one and ("from" in one) != ("to" in one):
                problems.append("%s: route goes from a pad to a pad, or along points" % where)
        for point in one.get("points") or ():
            if what in ("route", "route_pair"):
                good = len(point) in (2, 3) and not any(isinstance(v, str) for v in point[:2])
                if not good or (len(point) == 3 and not isinstance(point[2], str)):
                    problems.append(
                        '%s: a point of %s is [x, y], or [x, y, "B.Cu"]: a via there, on from it on that layer' % (where, what))
                    break
            elif len(point) != 2 or any(isinstance(v, str) for v in point):
                problems.append("%s: a corner is [x, y] in mm" % where)
                break


REFS = 'parts by name, ["R1", "D1"]'
PINS = 'pins, "R1.1" or "U1.VCC"'


def _which():
    return string("with several: its name")


def _names(description, most=500):
    return array(string(), description, 1, most)


# -------------------------------------------------------------------------------------------------- the design itself
def _extra_design(args, problems):
    what = args.get("action", "new")
    if what == "open" and "path" not in args:
        problems.append("open needs path: the .kicad_pro, .kicad_sch or .kicad_pcb file, KiCad 5's .pro, or EAGLE's .sch or .brd")
    if what != "open" and "path" in args:
        problems.append("path goes with action open")
    if what == "rename" and "name" not in args:
        problems.append("rename needs name")
    if what == "delete" and "design" not in args:
        problems.append("delete needs design: the name of the one that goes")
    if what != "new" and "layers" in args:
        problems.append("layers goes with action new (electronics_board's layers changes a board that is there)")
    if args.get("layers", 2) % 2:
        problems.append("layers is an even number: 2, 4, 6...")


def define_design(opens=True):
    actions = ("new", "open", "rename", "delete") if opens else ("new", "rename", "delete")
    properties = {
        "action": enum(actions, "what to do", default="new"),
        "name": string("the design's (new) name"),
        "layers": integer("new: copper layers", default=2, minimum=2, maximum=32),
        "design": _which(),
    }
    examples = [example({"action": "new", "name": "Lamp"}, "an empty schematic and a 2-layer board")]
    if opens:
        properties["path"] = string("open: the KiCad or EAGLE file (full path)")
        examples.append(example({"action": "open", "path": "~/boards/sensor/sensor.kicad_pro"}, "a KiCad project"))
        examples.append(example({"action": "open", "path": "~/boards/sensor/sensor.brd"}, "an EAGLE design, sensor.sch with it"))
    define(
        "electronics_design",
        "Electronics Design",
        "electronics",
        "ELECTRONICS > New Electronics Design",
        "Start an electronics design (a schematic and its board, always linked) in the open design"
        + (", or open a KiCad project or an EAGLE design as one" if opens else "")
        + ". action new: an empty one with 2, 4 or more copper layers. "
        + ("open: path is a .kicad_pro, .kicad_sch or .kicad_pcb file, a .pro or .sch of KiCad 5, or a .sch or .brd of EAGLE 6 or newer "
           "(the other one beside it comes along); the schematic, the board, the footprints and the rules "
           "come in, and the answer says what of it Fission 180 keeps but does not understand. " if opens else "")
        + "rename; delete: the whole electronics design with its 3D board (only when the person asks; Undo brings it back). Then: electronics_schematic draws the circuit, electronics_board makes the board, electronics_check checks "
        "both, electronics_export writes the maker's files, electronics_to_design puts the board into the 3D design; "
        "electronics_info reads what is there. Everything goes by names: parts R1, pins R1.1 or U1.VCC, nets GND.",
        schema(properties),
        extra=_extra_design,
        needs=(),
        own_id=False,
        title_fn=lambda a: "AI: " + {"open": "Open Electronics Files", "rename": "Rename Electronics Design", "delete": "Delete Electronics Design"}.get(
            a.get("action"), "New Electronics Design"),
        examples=examples,
    )


def define_info():
    define(
        "electronics_info",
        "Electronics Info",
        "electronics",
        "ELECTRONICS > Design Manager",
        "Read an electronics design: its parts, nets, sheets, the board's size and layers, what is not connected or routed "
        "yet. show: parts (name, value, package, place on the sheet and on the board), nets (each with its pins), pins (of the "
        "parts in refs: number, name, what it does, net, place), board (outline, layers), routing (tracks and vias of nets), "
        "rules (clearances, widths, net classes), sheets. Left out: a summary. refs and nets narrow it down. Board "
        "coordinates are mm from the board's zero, x to the right, y up, as the window shows them.",
        schema(
            {
                "show": array(enum(SHOWS), "what to tell (default: a summary)", 1, len(SHOWS)),
                "refs": _names('only these parts, ["U1"]'),
                "nets": _names("only these nets"),
                "design": _which(),
            }
        ),
        changes=False,
        examples=[
            example({}, "a summary"),
            example({"show": ["pins"], "refs": ["U1"]}, "every pin of U1 with its net"),
            example({"show": ["nets", "routing"], "nets": ["GND"]}, "one net, its pins and its copper"),
        ],
    )


# ------------------------------------------------------------------------------------------------------ the library
PIN_KINDS = (
    "input", "output", "bidirectional", "tri_state", "passive", "power_in", "power_out", "open_collector", "open_emitter",
    "no_connect", "unspecified",
)


def _extra_library(args, problems):
    what = args.get("action", "search")
    takes = {
        "search": {"words", "category"},
        "show": {"part"},
        "families": {"words"},
        "make": {"name", "package", "footprint", "symbol", "pins", "value", "description", "source", "prefix"},
    }[what]
    extra = [k for k in args if k not in takes | {"action", "design"}]
    if extra:
        problems.append("%s does not take %s (it takes %s)" % (what, ", ".join(extra), ", ".join(sorted(takes))))
    if what == "show" and not args.get("part"):
        problems.append("show needs part: a name that search answers")
    if what == "make":
        if not args.get("name"):
            problems.append("make needs name")
        if "package" in args and "footprint" in args:
            problems.append("give package or footprint, not both")
        if "symbol" in args and "pins" in args:
            problems.append("give symbol or pins, not both")
        if "symbol" not in args and "pins" not in args:
            problems.append('make needs symbol (one that is there, "R") or pins (a box with these pins)')
    for n, pin in enumerate(args.get("pins") or ()):
        if not str(pin.get("number", "")).strip():
            problems.append("pins[%d]: number is empty" % n)


def define_library():
    define(
        "electronics_library",
        "Electronics Library",
        "electronics",
        "ELECTRONICS > LIBRARY > Library",
        'Find and make electronic parts. search: words ("resistor 0805", "usb c", "attiny"), all must fit; the answer has '
        "each part's name for electronics_schematic's place. Without words: the categories. show: one part with its pins "
        "(number, name, what it does), its pads and its size. make: a part of the design's own: a footprint that is there, or a "
        "package {family, sizes} made from a family's sizes in mm, with a symbol that is there (R, LED) or a box with "
        "your pins. A real part's sizes and pins come from its data sheet, never from memory: say in source which one. "
        "families: the packages that can be made and the sizes each takes. The name also finds it again: a part of the design "
        "comes before one of the library. search and show also look in My Library and the other libraries on this computer that are "
        "switched on (from says which); place takes the name as it is given, and copies the part into the design.",
        schema(
            {
                "action": enum(("search", "show", "make", "families"), "what to do", default="search"),
                "words": string("search, families: words, all must fit"),
                "category": string("search: only this category"),
                "part": string("show: the part's name"),
                "name": string("make: the new part's name"),
                "package": obj(
                    {
                        "family": string("the family (action families)"),
                        "sizes": {"type": "object", "description": "its sizes by name: millimetres and counts"},
                    },
                    ["family"],
                    "make: a footprint made from sizes",
                ),
                "footprint": string("make: a footprint that is there"),
                "symbol": string("make: a symbol that is there"),
                "pins": array(
                    obj(
                        {
                            "number": string("the pad's number"),
                            "name": string("VCC, OUT..."),
                            "kind": enum(PIN_KINDS, "what it does", default="passive"),
                            "side": enum(("left", "right", "top", "bottom"), "of the box"),
                        },
                        ["number"],
                    ),
                    "make: the pins of a symbol of its own", 1, 1000,
                ),
                "value": string("make: its value"),
                "description": string("make: what it is"),
                "source": string("make: where the sizes and pins are from"),
                "prefix": string("make: the letter of its names (R, U, J)"),
                "design": _which(),
            }
        ),
        extra=_extra_library,
        needs=(),
        own_id=False,
        title_fn=lambda a: "AI: New Component %s" % (a.get("name") or ""),
        examples=[
            example({"words": "led 0805"}, "find parts"),
            example({"action": "show", "part": "LED 0805"}, "its pins, pads and size"),
            example({"action": "families"}, "the packages that can be made from sizes"),
        ],
    )


# --------------------------------------------------------------------------------------------- parts of the design's own
def _extra_part(args, problems):
    check_operations(PART, args, problems)
    for n, one in enumerate(args.get("ops") or ()):
        where, what = "ops[%d] (%s)" % (n, one.get("do")), one.get("do")
        if what == "pins" and not all(isinstance(pin, dict) and pin.get("number") for pin in one.get("pins") or ()):
            problems.append('%s: pins is a list of {"number": "1", "name": "VCC", "kind": "power_in", "side": "top"}' % where)
        if what == "spice" and not all(isinstance(pin, str) for pin in one.get("pins") or ()):
            problems.append('%s: pins is a list of pin numbers in the order of the model\'s nodes, ["1", "2"]' % where)
        if what == "pads" and not (isinstance(one.get("pads"), list) and all(isinstance(pad, dict) and "at" in pad for pad in one["pads"])):
            problems.append('%s: pads is a list of {"number": "1", "at": [x, y], "size": [w, h]}' % where)
        if what == "connect" and "pads" in one and not isinstance(one["pads"], dict):
            problems.append('%s: pads is {pin: [pads]}, like {"1": ["1"], "2": ["2", "4"]}' % where)
        if what == "model" and sum(key in one for key in ("file", "body", "none")) > 1:
            problems.append("%s: give one of file, body and none" % where)


def define_part():
    either = {"description": "see the operation"}
    define(
        "electronics_part",
        "Edit Own Part",
        "electronics",
        "ELECTRONICS > LIBRARY > Create, Symbol, Footprint, Package, Connect",
        "Change the electronic parts of a design's own, by a list of operations: one undo step, all or none. Fission 180's own parts "
        "never change: copy one first (copy: part, name). A part that is not there at all: electronics_library make.\n"
        "set: description, category, value, prefix (R, U), datasheet, checked_with (where its sizes and pins are from), license and "
        "source (what the maker or the person said, never a guess), fields {Manufacturer, MPN...}. pins: the symbol's pins; the box "
        "draws itself; keep: the ones that are there stay. package: a package {family, sizes} made from sizes, or a footprint that "
        "is there. pads: pads by hand (replace: instead of the ones there). outline: the body [across, down] round the middle of the pads, "
        "with silkscreen and courtyard. draw_symbol, draw_footprint: a line, rectangle, circle, arc, polygon (shape) or a text at points, "
        "on the symbol or the silkscreen (replace: instead of what is drawn there). connect: pads {pin: [pads]}, or by_name: pins to pads called as their number or name. model: "
        "the 3D shape: file (STEP) or body of this design (z up), kept in the design; at [x, y, z] mm and turn [x, y, z] degrees "
        "move it on the pads; none takes it away. spice: device (R, C, L, D, Q, M, J, X), its pins in the model's order, model, "
        "card. variant: the same symbol, another package to come. update: the placed ones (parts; all without) take what the "
        "library has now, and all without parts take in what is new in the libraries on this computer first; without it they stay as they "
        "were placed. rename, delete (also a symbol or a footprint that no part uses).\n"
        "Pads: mm, x right, y up. The answer says for each part whether it can be placed and what is still open.",
        schema(
            {
                "ops": array(
                    obj(
                        {
                            "do": enum(tuple(PART), "the operation"),
                            "part": string("the part's name"),
                            "parts": _names("update: these parts"),
                            "name": string("copy, variant, rename: the new name"),
                            "description": string("what it is"),
                            "category": string("where the list has it"),
                            "value": string("what a placed one shows"),
                            "prefix": string("the letters before its number"),
                            "datasheet": string("a web address or file"),
                            "checked_with": string("the data sheet and page its sizes and pins are from"),
                            "license": string("as its maker says it"),
                            "source": string("who made it or where it is from"),
                            "fields": {"type": "object", "description": '{"MPN": "...", "Manufacturer": "..."}'},
                            "pins": dict(either, type="array", description='pins: [{"number", "name", "kind", "side"}]; spice: ["1", "2"]'),
                            "keep": boolean("pins: the other pins stay", default=False),
                            "package": {"type": "object", "description": '{"family": "soic", "sizes": {...}}: electronics_library families'},
                            "footprint": string("package: a footprint that is there"),
                            "pads": dict(either, description='pads: [{"number", "at": [x, y], "size": [w, h], "kind": smd|thru|npth, "drill", "shape", "angle"}]; connect: {pin: [pads]}'),
                            "replace": boolean("instead of the ones there", default=False),
                            "shape": SHAPE,
                            "points": array(numbers(2, "mm"), "draw_...: y up", 1, 200),
                            "text": string("... instead of shape"),
                            "size": numbers(2, "outline: the body [across, down] mm"),
                            "courtyard": number("outline: how far outside, mm (0.25)"),
                            "by_name": boolean("connect: by number or name", default=False),
                            "file": string("model: a STEP file (a full path)"),
                            "body": string("model: a body of this design"),
                            "none": boolean("model: take it away", default=False),
                            "at": numbers(3, "model: [x, y, z] mm"),
                            "turn": numbers(3, "model: [x, y, z] degrees"),
                            "device": string("spice: R, C, L, D, Q, M, J or X"),
                            "model": string("spice: the model's name"),
                            "card": string("spice: the .model or .subckt text, as the maker gives it"),
                        },
                        ["do"],
                    ),
                    "the operations, in order", 1, 200,
                ),
                "design": _which(),
            },
            ["ops"],
        ),
        extra=_extra_part,
        own_id=False,
        title_fn=lambda a: "AI: Library%s" % _kinds(a),
        examples=[
            example({"ops": [{"do": "copy", "part": "LED 0805", "name": "Status LED"}, {"do": "set", "part": "Status LED", "value": "Green"}]}, "a copy to change"),
            example({"ops": [{"do": "model", "part": "Status LED", "at": [0, 0, 0.1]}]}, "its 3D shape a little higher"),
            example({"ops": [{"do": "draw_footprint", "part": "Status LED", "text": "ST", "points": [[0, 2]]}]}, "a text on its silkscreen"),
            example({"ops": [{"do": "update"}]}, "the placed parts take what the libraries have now"),
        ],
    )


def _extra_library_files(args, problems):
    what = args.get("action")
    into = what == "keep" or what == "import" and args.get("into") == "my_library"
    for key, of in [(key, ("import", "keep")) for key in ("license", "source", "replace")] + [
        ("into", ("import",)), ("name", ("export",)), ("overwrite", ("export",)), ("on", ("libraries",)), ("forget", ("libraries",))]:
        if key in args and what not in of:
            problems.append("%s goes with action %s" % (key, " or ".join(of)))
    for key in ("category", "supplier", "number"):
        if key in args and not into:
            problems.append("%s goes with My Library: action keep, or import with into my_library" % key)
    if what in ("look", "import", "export") and not args.get("path"):
        problems.append("path is needed: the file or folder")
    if what == "keep" and "path" in args:
        problems.append("path does not go with action keep: My Library has its own folder")
    if what == "keep" and not args.get("names"):
        problems.append("names is needed: which parts of the design")
    if what == "libraries" and ("on" in args or "forget" in args) and not args.get("path"):
        problems.append("path is needed: which library")


def define_library_files():
    define(
        "electronics_library_files",
        "Import, Export and Keep Parts",
        "electronics",
        "ELECTRONICS > LIBRARY > More > Import, Export, Copy to My Library, Libraries on This Computer",
        "Library files of KiCad and EAGLE. look: what a .kicad_sym, .kicad_mod or .lbr, a .pretty folder or a folder of them has, and the license it states; "
        "also a part website's .zip with such files and a STEP file, which become one part. "
        "import: takes its symbols and footprints (names: only these) into the design's own library, or with into my_library into My Library, "
        "which every design can place from. license and source: only what "
        "the files or the person say; ask when they say nothing, or leave them out: the part then says 'not stated'. export: writes "
        "parts of the design (names; else all its own) into the folder path as a .kicad_sym, a .pretty folder and STEP files. "
        "keep: copies parts of the design (names) into My Library. libraries: which libraries on this computer are searched (My Library, an "
        "installed KiCad's, further ones); with path one is added to the list (it stays where it is and is only read), on switches it, "
        "forget takes it off the list.",
        schema(
            {
                "action": enum(("look", "import", "export", "keep", "libraries"), "what to do"),
                "path": string("the file or folder (a full path)"),
                "names": _names("only these"),
                "into": enum(("design", "my_library"), "import: where to", default="design"),
                "license": string("import, keep: the license as its maker states it"),
                "source": string("import, keep: who made it, where it is from"),
                "category": string("into My Library: where it stands there"),
                "supplier": string("into My Library: who sells it"),
                "number": string("into My Library: its part number"),
                "replace": boolean("import, keep: instead of ones of the same name", default=False),
                "on": boolean("libraries: searched or not"),
                "forget": boolean("libraries: off the list; its files stay", default=False),
                "name": string("export: the library's name (default: the design's)"),
                "design": _which(),
            },
            ["action"],
        ),
        writes_files=True,
        confirm_overwrite=True,
        extra=_extra_library_files,
        needs=(),
        own_id=False,
        title_fn=lambda a: "AI: Import Library",
        examples=[example({"action": "look", "path": "/home/me/parts/mine.kicad_sym"}, "what a library has"),
                  example({"action": "import", "path": "/home/me/Downloads/part.zip", "into": "my_library", "source": "the maker's website"}, "a downloaded part for every design"),
                  example({"action": "keep", "names": ["Status LED"], "category": "LEDs"}, "a part of this design for every design"),
                  example({"action": "libraries"}, "which libraries on this computer are searched")],
    )


# ---------------------------------------------------------------------------------------------------- the schematic
def _kinds(args):
    ops = args.get("ops") or ()
    kinds = list(dict.fromkeys(str(one.get("do")) for one in ops if isinstance(one, dict)))
    return ": %s" % ", ".join(kinds[:3]) if kinds else ""


CIRCUIT = [
    {"do": "place", "part": "Pin header 1x02", "ref": "J1", "nets": {"1": "+5V", "2": "GND"}},
    {"do": "place", "part": "Resistor 0805", "ref": "R1", "value": "330", "nets": {"1": "+5V", "2": "LED_A"}},
    {"do": "place", "part": "LED 0805", "ref": "D1", "nets": {"A": "LED_A", "K": "GND"}},
]


def define_schematic():
    define(
        "electronics_schematic",
        "Schematic",
        "electronics",
        "ELECTRONICS > SCHEMATIC",
        "Draw or change the schematic: ops is a list, done in order as one undo step; when one cannot be done nothing is "
        "changed. Give a circuit the way a netlist does: place every part with nets {pin: net name}, or place, then connect. "
        "Without at the parts are laid out for you (signals left to right, supplies up, grounds down): wires at right angles, "
        "power symbols for GND, +5V, VCC and the like, labels where a wire would be long. The board follows by itself.\n"
        "place: part (a name of electronics_library), ref (else the next free: R1), value, nets, at, angle, mirror, unit, "
        "fields. connect: pins, all on one net; net names it; how: auto, wire, label or power. disconnect: pins (or a whole net) "
        "lose their wires. no_connect: pins left open on purpose (refs: every pin of these parts that is still free). wire: along points. label: a net's name at a pin or a "
        "point; kind local (this sheet), global (every sheet), sheet (up to the sheet above). name_net: net gets another "
        "name. move: refs to at, or by [dx, dy], turned to angle; wires follow. set: value, footprint, name (another "
        "R number), fields (Sim.Device: how it is simulated, - leaves it out), fitted. delete: parts, a net's wires, the wire, name or "
        "drawing at a place, or a whole sheet. sheet: a new sheet inside the first one, or another name for sheet. arrange: "
        "draws the sheet anew, the circuit stays the same. number: R1, R2... in order. text: a note. swap: two pins of a part that do the "
        "same, or the two units they are on, change places. replace: refs become another part, wires stay. bus: a bus along points, "
        "net its name, D[0..7]; breakout: its nets come out at a place, or the open pins of refs get nets with names. draw: a shape that "
        "joins nothing. miter: the corner at a place is cut off, or made again. split: a wire at the first point is led over the second. "
        "optimize: wires in one line become one.\n"
        "Sheet coordinates: mm, x to the right, y up, from the sheet's lower left corner; pins stand on a 1.27 mm grid. The "
        "answer says what changed in the nets and which pins are open.",
        schema(
            {
                "ops": array(
                    obj(
                        {
                            "do": enum(tuple(SCHEMATIC), "the operation"),
                            "part": string("a part of the library"),
                            "ref": string("its name, R1"),
                            "refs": _names(REFS),
                            "value": string("4.7k, 100nF, Red"),
                            "nets": {"type": "object", "description": '{pin: net}, {"1": "+5V", "2": "LED_A"}'},
                            "pins": _names(PINS),
                            "net": string("a net's name"),
                            "how": enum(("auto", "wire", "label", "power"), "connect: drawn as", default="auto"),
                            "kind": enum(("local", "global", "sheet"), "label", default="local"),
                            "at": numbers(2, XY),
                            "by": numbers(2, "[dx, dy] mm"),
                            "angle": number("0, 90, 180, 270 (counter-clockwise)"),
                            "mirror": enum(("", "x", "y"), "x: upside down, y: left to right"),
                            "points": array(numbers(2, XY), "the corners", 2, 200),
                            "shape": SHAPE,
                            "unit": integer("which gate of a part with several", minimum=1, maximum=100),
                            "footprint": string("another package"),
                            "name": string("name_net, set, sheet: the new name"),
                            "fields": {"type": "object", "description": '{"MPN": "..."}'},
                            "fitted": boolean("false: not put on the board (DNP)"),
                            "text": string("what to write"),
                            "sheet": string("the sheet (default: the first)"),
                        },
                        ["do"],
                    ),
                    "the operations, in order", 1, 500,
                ),
                "design": _which(),
            },
            ["ops"],
        ),
        extra=_extra_schematic,
        own_id=False,
        title_fn=lambda a: "AI: Schematic" + _kinds(a),
        examples=[
            example({"ops": CIRCUIT}, "a whole circuit: a connector, a resistor and an LED"),
            example({"ops": [{"do": "connect", "pins": ["R1.2", "D1.A"]}]}, "a wire from pin to pin"),
            example(
                {"ops": [{"do": "set", "refs": ["R1"], "value": "470"}, {"do": "arrange"}]},
                "a value, and the sheet drawn anew",
            ),
            example({"ops": [{"do": "swap", "pins": ["R1.1", "R1.2"]}]}, "two pins that do the same change places"),
        ],
    )


# -------------------------------------------------------------------------------------------------------- the board
def define_board(autoroute=True):
    table = tuple(key for key in BOARD if autoroute or key != "autoroute")
    first = [{"do": "arrange"}, {"do": "pour", "net": "GND", "layers": ["B.Cu"]}]
    define(
        "electronics_board",
        "2D PCB",
        "electronics",
        "ELECTRONICS > 2D PCB",
        "Make or change the board: ops is a list, done in order as one undo step; when one cannot be done nothing is changed. "
        "The parts and their connections come from the schematic. The usual order: outline, arrange, a look "
        "(electronics_picture), place for what should stand elsewhere, rules or net_class, pour GND, "
        + ("autoroute, " if autoroute else "route, ") + "electronics_check.\n"
        "outline: size [w, h] (radius: of its corners) with its lower left corner at `at` (default [0, 0]), or points, or a round "
        "one: diameter about at. cutout: the same, inside it. hole: a mounting hole at, diameter (M3: 3.2), pad: a copper "
        "ring. layers: count (2, 4...), thickness. arrange: places all parts (or refs) for you, and draws an outline that fits "
        "when there is none. place: refs to at or by, angle, side front or back; the tracks on it follow. lock: on false "
        "unlocks; nets: their traces; everything: all parts. route: from a pad to a pad, or along points: [x, y], or [x, y, layer] for "
        "a via there; without points "
        "it finds the way itself; net alone routes all of that net. route_pair: a differential pair (D+ and D-, CLK_P and "
        "CLK_N), from a pad of one to the pad of the same signal; points: where both change the layer over vias. fanout: a via at each surface pad of refs, or of net. "
        + ("autoroute: every net (or nets) that is still open. " if autoroute else "")
        + "via. pour: copper of a net on layers (default: the back), the whole board or inside points. keepout: no tracks, vias "
        "or pour inside points. unroute: takes tracks and vias away (at: from pad to pad there). rules: the maker's smallest clearance, width, edge "
        "distance, ring, via and drill. net_class: width, clearance and via for nets. text: on the silkscreen. delete: a hole "
        "(refs), or what lies at a point. replace: another footprint with the same pins. dimension: the distance between two points, "
        "its line through at; way: parallel, horizontal or vertical. draw: a shape on the silkscreen or another layer. slice: cuts every trace "
        "the line between two points crosses, width: the gap. split: the trace at a place in two. miter: its corner there is cut off, "
        "radius from it, or rounded (way round). optimize: pieces in one line become one. stitch: vias every pitch (2.54) between a "
        "net's pours on two layers.\n"
        "Coordinates: mm, x to the right, y up. Layers: F.Cu (top), In1.Cu..., B.Cu (bottom), F.SilkS. The answer says what is "
        "still not routed.",
        schema(
            {
                "ops": array(
                    obj(
                        {
                            "do": enum(table, "the operation"),
                            "refs": _names(REFS),
                            "at": numbers(2, XY),
                            "by": numbers(2, "[dx, dy] mm"),
                            "angle": number("degrees, counter-clockwise from above"),
                            "side": enum(("front", "back")),
                            "size": numbers(2, "[width, height] mm"),
                            "radius": number("of the corners (mm)", minimum=0),
                            "diameter": positive("(mm)"),
                            "points": array(
                                {"type": "array", "items": {"type": ["number", "string"]}},
                                '[[x, y], ...]; route: [x, y, "B.Cu"] puts a via there', 2, 5000),
                            "shape": SHAPE,
                            "fill": boolean(),
                            "pitch": positive("stitch: mm"),
                            "from": string('route: a pad, "R1.1"'),
                            "to": string("route: the other pad"),
                            "net": string("a net's name"),
                            "nets": _names("nets by name", 1000),
                            "layer": string("F.Cu, In1.Cu, B.Cu, F.SilkS"),
                            "layers": array(string(), '["F.Cu", "B.Cu"]', 1, 32),
                            "width": number("a track's, a line's, a gap (mm)", minimum=0),
                            "clearance": number("the gap to other copper (mm)", minimum=0),
                            "edge": number("copper to the board's edge (mm)", minimum=0),
                            "annular": number("the smallest ring round a hole (mm)", minimum=0),
                            "via": positive("a via's diameter (mm)"),
                            "drill": positive("a hole's diameter (mm)"),
                            "pad": positive("hole: the copper ring's diameter (mm)"),
                            "connect": enum(("thermal", "solid", "none"), "pour: how pads join it", default="thermal"),
                            "rank": integer("pour: 1 goes first", minimum=1, maximum=6),
                            "count": integer("copper layers", minimum=2, maximum=32),
                            "thickness": positive("the board's (mm)"),
                            "name": string("net_class: its name"),
                            "footprint": string('replace: its name, "R_0603"'),
                            "way": enum(("parallel", "horizontal", "vertical", "round"), "dimension; miter: round"),
                            "text": string("what to write"),
                            "height": positive("a letter's (mm)"),
                            "on": boolean("false: unlock"),
                            "everything": boolean("lock, unroute"),
                        },
                        ["do"],
                    ),
                    "the operations, in order", 1, 1000,
                ),
                "design": _which(),
            },
            ["ops"],
        ),
        extra=_extra_board,
        own_id=False,
        title_fn=lambda a: "AI: Board" + _kinds(a),
        examples=[
            example({"ops": first + ([{"do": "autoroute"}] if autoroute else [])}, "a first board from the schematic"),
            example(
                {"ops": [{"do": "outline", "size": [40, 25], "radius": 2},
                         {"do": "place", "refs": ["J1"], "at": [4, 12.5], "angle": 90}]},
                "a 40 x 25 mm board, the connector at its left edge",
            ),
            example(
                {"ops": [{"do": "net_class", "name": "Power", "nets": ["+5V", "GND"], "width": 0.6},
                         {"do": "route", "from": "J1.1", "to": "R1.1"}]},
                "wide supply tracks, one of them routed",
            ),
            example({"ops": [{"do": "lock", "everything": True}, {"do": "draw", "shape": "circle", "points": [[5, 5], [7, 5]]}]},
                    "the parts stay where they are; a ring on the silkscreen"),
        ],
    )


# -------------------------------------------------------------------------------------------- check, files, 3D, picture
def define_check(kinds=("erc", "drc")):
    what = {
        "erc": "erc (the schematic: open pins, inputs nothing drives, outputs on each other, supplies nobody feeds)",
        "drc": "drc (the board: clearances, widths, holes, edges, silkscreen, parts on each other, what is not routed)",
    }
    define(
        "electronics_check",
        "ERC and DRC",
        "electronics",
        "ELECTRONICS > VALIDATE > ERC, RULES > DRC",
        "Check an electronics design: " + ", ".join(what[k] for k in kinds) + ". All when left out. Each finding: the rule, "
        "error or warning, a sentence, where it is and what usually helps. Errors must go before the board is ordered; a "
        "warning can be right as it is. rules narrows it to some rules.",
        schema(
            {
                "which": enum(("all",) + tuple(kinds), "what to check", default="all"),
                "rules": array(string(), 'only these, ["clearance", "unconnected_items"]', 1, 100),
                "limit": integer("findings answered at most", default=40, minimum=1, maximum=1000),
                "design": _which(),
            }
        ),
        changes=False,
        examples=[
            example({}, "everything"),
            example({"which": kinds[-1], "rules": ["clearance"]}, "one rule"),
        ],
    )


def _extra_simulate(args, problems):
    words = str(args.get("analysis", "op")).strip().lstrip(".").split()
    kind = words[0].lower() if words else ""
    most = {"op": 0, "tran": 2, "ac": 4, "dc": 4}.get(kind)
    if most is None:
        problems.append('analysis begins with op, tran, dc or ac: "tran 10u 5m"')
    elif len(words) - 1 < most:
        problems.append("%s needs %d values: %s" % (kind, most, {
            "tran": '"tran <step> <end>"', "ac": '"ac dec <points each decade> <from Hz> <to Hz>"',
            "dc": '"dc <supply net> <from V> <to V> <step V>"'}[kind]))
    for net, given in (args.get("supplies") or {}).items():
        if isinstance(given, bool) or not (given is None or isinstance(given, (int, float, str))):
            problems.append('supplies: %s is a voltage (12), a source in SPICE\'s words ("PULSE(0 5 0 1n 1n 1m 2m)") or null' % net)
    for name, how in (args.get("switches") or {}).items():
        if not isinstance(how, str):
            problems.append('switches: %s is "open", "closed", or the number of a pin as a text ("3")' % name)


def define_simulate():
    define(
        "electronics_simulate",
        "Simulate Circuit",
        "electronics",
        "ELECTRONICS > SIMULATE > Simulate",
        "Calculate what the drawn circuit does (SPICE), before a board is made: voltages of all nets against GND and the parts' "
        'currents. analysis: "op" (at rest), "tran 10u 5m" (over time: step, end), "dc +5V 0 12 0.1" (a supply net swept: from, '
        'to, step), "ac dec 20 10 1meg" (over frequency: points each decade, from, to Hz). A net called +5V or 3V3 is supplied '
        "with that voltage by itself; supplies says the others: a number of volts, or a source in SPICE's words "
        "(PULSE(0 5 0 1n 1n 1u 2u), SIN(0 1 1k), DC 0 AC 1: ac needs one with AC); sources the person set in the window count too. Answers op with every value; the others with "
        "min, max, last, period or corner frequency of each curve, and with points for the curves you name. verdict holds each part against "
        "what it stands: over_limit, look_at (an LED that stays dark, a regulator that gives too little, what this analysis cannot show and the one that does), "
        "seen (an LED blinks: how often, with what current), no_limit_known, and not_simulated "
        "with what the rule check finds about those parts' wiring. It is no proof that the circuit works: pass on what was left out. "
        "switches says how buttons and switches stand. Changes nothing.",
        schema(
            {
                "analysis": string("op, or tran, dc, ac with their values; left out: op, or over some periods where the circuit switches on and off by itself (a 555 that blinks an LED)"),
                "supplies": {"type": "object", "description": 'net to its source, {"VIN": 12}; null: none for this net'},
                "switches": {"type": "object", "description": 'switch to how it stands, {"SW1": "closed", "SW2": "3"} (a change-over switch: the pin its middle one joins); the others as the person set them, else open'},
                "curves": array(string(), 'only these, with points: ["V(OUT)", "I(R1)"]', 1, 12),
                "points": integer("points of each curve at most", default=40, minimum=2, maximum=60),
                "design": _which(),
            }
        ),
        extra=_extra_simulate,
        changes=False,
        examples=[
            example({}, "every voltage and current at rest; a blinker over some periods"),
            example({"analysis": "tran 1m 2", "curves": ["V(OUT)"]}, "a curve over two seconds"),
        ],
    )


def _extra_export(args, problems):
    if args.get("zip") and args.get("what") and "gerber" not in args["what"]:
        problems.append("zip packs what gerber writes: ask for gerber too")


def define_export(kinds=("gerber", "bom", "positions", "drawing", "kicad")):
    words = {
        "gerber": "gerber (the copper, mask, silkscreen and outline layers with the drill files: what a board maker needs; zip true packs them into the one file most makers take)",
        "bom": "bom (the parts list, CSV)",
        "positions": "positions (where a machine puts the parts, CSV)",
        "drawing": "drawing (both sides in real size, PDF, to print and lay the parts on)",
        "kicad": "kicad (the whole project as KiCad files)",
    }
    usual = [k for k in kinds if k != "kicad"]
    examples = []
    if "gerber" in kinds:
        examples.append(example({"folder": "~/boards/lamp", "zip": True}, "everything to order the board and its parts"))
        examples.append(example({"folder": "~/boards/lamp", "maker": "jlcpcb", "zip": True}, "the same for one maker's order page"))
    if "kicad" in kinds:
        examples.append(example({"folder": "~/boards/lamp/kicad", "what": ["kicad"]}, "as a KiCad project"))
    define(
        "electronics_export",
        "Manufacturing Files",
        "electronics",
        "ELECTRONICS > MANUFACTURING > Export",
        "Write an electronics design's files into a folder: " + ", ".join(words[k] for k in kinds if k in words)
        + (". Left out: %s" % ", ".join(usual) if usual else "")
        + ". The answer names every file. A board with errors is written all the same and the answer says so: run "
        "electronics_check first.",
        schema(
            {
                "folder": string("where (a full path; made when it is not there)"),
                "what": array(enum(tuple(kinds)), "the files", 1, len(kinds)),
                "maker": enum(("any", "jlcpcb", "pcbway", "seeed"), "whose columns the two lists get", default="any"),
                "zip": boolean("also one .zip for the board maker", default=False),
                "design": _which(),
            },
            ["folder"],
        ),
        changes=False,
        writes_files=True,
        confirm_overwrite=True,
        extra=_extra_export,
        examples=examples,
    )


def define_picture():
    define(
        "electronics_picture",
        "Look at Schematic or Board",
        "electronics",
        "ELECTRONICS > SCHEMATIC / 2D PCB",
        "A picture of the schematic or the board, to see your own work: after every arrange and before every export. view: "
        "schematic (sheet: which one) or board. layers: only these of the board (F.Cu, B.Cu, F.SilkS...); nets are drawn "
        "bright; refs: the picture zooms to these parts. path: also saved there as a PNG.",
        schema(
            {
                "view": enum(("schematic", "board"), "what to look at", default="board"),
                "sheet": string("the schematic's sheet (default: the first)"),
                "layers": array(string(), 'only these of the board, ["F.Cu"]', 1, 64),
                "refs": _names("zoom to these parts", 200),
                "nets": _names("show these nets bright", 200),
                "width": integer("pixels", default=1200, minimum=200, maximum=4000),
                "path": string("also write a PNG here (a full path)"),
                "design": _which(),
            }
        ),
        changes=False,
        writes_files=True,
        confirm_overwrite=True,
        examples=[
            example({"view": "schematic"}, "the first sheet"),
            example({"view": "board", "nets": ["GND"]}, "the board, one net bright"),
        ],
    )


def define_3d():
    define(
        "electronics_to_design",
        "3D PCB",
        "electronics",
        "ELECTRONICS > 3D PCB",
        "Put the board with its parts into the 3D design as a component (outline, holes, thickness, a 3D model for each part), to "
        "measure it, joint it and build its case round it: then move_copy, joint, shell and the other tools take it like any "
        "component. Its underside lies on the XY plane, the board's zero on the origin, x and y as on the board. Once it is there it "
        "follows every change of the board by itself; calling it again brings everything up to date. outline: a sketch of the design "
        "whose closed curves become the board's edge (inner ones: cut-outs), and stay it: a change of the sketch changes the "
        "board (follow false: taken once). own: the link ends, the outline stays. Then place the parts inside with electronics_board. "
        "The answer's for_a_case has the boxes of the board and its connectors and the screw holes, in the design's coordinates. "
        "enclosure: makes a box and a lid round the board in the same call ({} takes the usual sizes; called again it changes that "
        "box): standoffs under the mounting holes, cut-outs for the connectors at the edge, and it follows the board. It is made of "
        "sketches and extrudes with user parameters (Case_Wall ...): add your own steps with the ordinary tools. show: what the 3D board "
        "has besides (the list is all of it): print (traces and silkscreen as a picture), vias (holes of small ones), copper (traces as bodies, slow).",
        schema(
            {
                "outline": string('a sketch (id or name), or "own"'),
                "follow": boolean("the sketch from now on", default=True),
                "enclosure": obj(
                    {
                        "wall": positive("mm; 2"),
                        "clearance": number("board to wall; 1"),
                        "radius": number("outer corners; 3"),
                        "floor": positive(),
                        "lid": positive(),
                        "below": positive("room under the board"),
                        "above": positive("... over it"),
                        "standoff": positive("diameter"),
                        "screw": positive("its hole"),
                        "split": number("lid begins at, over the board"),
                        "gap": number("round a connector; 0.5"),
                        "openings": {"type": "object", "additionalProperties": {"type": "boolean"},
                                     "description": '{"J1": false}: no cut-out there'},
                    },
                    description="a box and a lid round it (mm; the rest is worked out)",
                ),
                "show": array(enum(("print", "vias", "copper")), "all it shows", 0, 3),
                "design": _which(),
            }
        ),
        own_id=False,
        title_fn=lambda a: "AI: Enclosure" if a.get("enclosure") is not None else "AI: 3D PCB",
        examples=[
            example({}, "the board as a component"),
            example({"outline": "Board outline"}, "its edge from a sketch, and following it"),
            example({"show": ["print", "vias"]}, "the holes of small vias too"),
            example({"enclosure": {"wall": 2.5, "openings": {"J1": True}}}, "a box and a lid round it"),
        ],
    )


define_design()
define_info()
define_library()
define_part()
define_library_files()
define_schematic()
define_board()
define_check()
define_simulate()
define_picture()
define_3d()
define_export()
