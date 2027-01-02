# SPDX-License-Identifier: LGPL-2.1-or-later
"""KiCad's board files (.kicad_pcb), read and written.

    board = pcb.read(text)                 text = pcb.write(board)
    found = pcb.load(text)                 text, notes = pcb.save(board)
    found.board, found.notes (sentences for the person), found.rules (KiCad 5: its net classes and limits stood in the
    board file; None for a newer one, whose rules are in the .kicad_pro: pro.py)

Read: KiCad 5 to 10. Written: KiCad 9's format; a board that was read from a newer format keeps that one, because KiCad 9
could not say all that is in it. How the pieces look: mod.py."""

from collections import namedtuple

from .. import model
from ..units import mm_text
from . import mod, sexpr
from .mod import BoardFileError, BoardFileError as Error, length, number, number_text  # noqa: F401
from .sexpr import Quoted
from ...i18n import tr

OLDEST = 20171130  # KiCad 5
Loaded = namedtuple("Loaded", "board notes rules")

_DRAWN = {"gr_" + word for word in mod.SHAPES}
_OTHER = {"dimension", "target", "table", "barcode", "point"}
# words of KiCad 5's file that only counted things or named the program
_COUNTS = {"host", "links", "no_connects", "drawings", "tracks", "zones", "modules", "nets", "area"}


# ------------------------------------------------------------------------------------------------- reading
def load(text):
    """Loaded(board, notes, rules) of a .kicad_pcb file's text; BoardFileError or SexprError (both ValueErrors)."""
    if not isinstance(text, str) or not text.strip():
        raise BoardFileError(tr("The board file is empty."))
    text = text.replace(")filter_ratio ", ")(filter_ratio ")  # (some releases of KiCad 9 forgot this bracket)
    if not text.lstrip("\ufeff \t\r\n").startswith("("):
        raise BoardFileError(tr("This is no board file of KiCad (it does not begin with a bracket)."))
    node = sexpr.parse(text)
    if sexpr.name(node) != "kicad_pcb":
        raise BoardFileError(tr("This is no board file of KiCad: it begins with ({word}", word=sexpr.name(node)))
    version = mod._version(node)
    if version < OLDEST:
        raise BoardFileError(
            tr("This board was made with KiCad 4 or older (format {version}). Open it in KiCad 5 or newer and save it there first.", version="%d" % (version),)
        )
    rd = mod.Reading(version, text)
    del text
    try:
        return _Board(rd, node).result()
    except (IndexError, TypeError, AttributeError, KeyError) as error:
        raise BoardFileError(tr("The board file is damaged: a piece of it is not whole.")) from error


def read(text):
    """The Board of a .kicad_pcb file's text."""
    return load(text).board


class _Board:
    def __init__(self, rd, node):
        self.rd = rd
        self.board = board = model.Board(tented=["front", "back"])
        self.node = node
        self.classes = []  # KiCad 5
        self.setup = {}
        self.no_drill = []
        self.nets_from_table = False
        rd.nets = {}
        counts = {}
        for key in ("layers", "net"):  # these are needed by the others
            for one in sexpr.children(node, key):
                self._guard(key, one, 0)
        if not board.layers:
            raise BoardFileError(tr("The board file has no list of layers."))
        self.copper = board.copper
        named = [str(name) for name in rd.nets.values() if name]
        self.nets_from_table = bool(rd.nets)
        self.seen = dict.fromkeys(named)
        for index, one in enumerate(node):
            if not index or not isinstance(one, list) or not one:
                continue
            key = one[0]
            if key in ("layers", "net"):
                continue
            counts[key] = counts.get(key, 0) + 1
            self._guard(key, one, counts[key])
            node[index] = None  # (big boards: what is read need not stay)

    def _guard(self, key, one, count):
        try:
            self._one(key, one)
        except (BoardFileError, IndexError, TypeError, AttributeError, KeyError, ValueError) as error:
            what = str(error) if isinstance(error, BoardFileError) else tr("it is not whole")
            if key in ("footprint", "module") and len(one) > 1 and not isinstance(one[1], list):
                said = tr("The board file is damaged in ({key} ...) {footprint}: {problem}", key=key, footprint="%s%s" % (one[1], _reference(one)), problem=what)
            elif key in ("layers", "net", "setup", "general"):
                said = tr("The board file is damaged in ({key} ...): {problem}", key=key, problem=what)
            else:
                said = tr("The board file is damaged in ({key} ...) number {number}: {problem}", key=key, number="%d" % count, problem=what)
            raise BoardFileError(said) from error

    def _one(self, key, one):
        rd, board = self.rd, self.board
        if key == "segment" or key == "arc":
            board.tracks.append(self._track(one, key == "arc"))
        elif key == "via":
            board.vias.append(self._via(one))
        elif key == "footprint" or key == "module":
            found = mod.read_footprint(rd, one, on_board=True)
            for zone in found.zones:
                zone.layers = self._plain_layers(zone.layers)
            board.footprints.append(found)
        elif key == "zone":
            found = mod.read_zone(rd, one)
            found.layers = self._plain_layers(found.layers)
            board.zones.append(found)
        elif key in _DRAWN:
            made = mod.read_graphic(rd, one, key[3:])
            made.uid = made.uid or rd.new_uid()
            board.graphics.append(made)
        elif key == "image":
            made = mod.read_image(rd, one)
            made.uid = made.uid or rd.new_uid()
            board.graphics.append(made)
        elif key in _OTHER:
            board.graphics.append(mod.read_other(rd, one))
        elif key == "group":
            board.groups.append(mod.read_group(rd, one))
        elif key == "net":
            rd.nets[str(one[1])] = str(one[2])
        elif key == "layers":
            self._layers(one)
        elif key == "setup":
            self._setup(one)
        elif key in ("version", "generator", "generator_version"):
            board.source[key] = int(number(one[1])) if key == "version" else str(one[1])
        elif key == "general":
            for part in one[1:]:
                if part[0] == "thickness":
                    board.thickness = length(part[1])
                elif part[0] == "legacy_teardrops" and not mod._flag(part):  # (what we write without being told)
                    pass
                elif part[0] not in _COUNTS and rd.version > OLDEST:
                    board.extra.append("(general %s)" % rd.raw(part))  # no-tr
        elif key == "paper" or key == "page":
            words = [str(x) for x in one[1:]]
            board.paper = " ".join(words)
        elif key == "title_block":
            self._title(one)
        elif key == "property":
            board.fields[str(one[1])] = str(one[2])
        elif key == "net_class":
            self.classes.append(one)
        elif key in _COUNTS:
            pass
        else:
            board.extra.append(rd.raw(one))

    def _plain_layers(self, names):
        if not any("*" in name or "&" in name for name in names):
            return names
        return mod.place.expand_layers(names, self.copper)

    def _layers(self, node):
        """The table: also the way from the file's own layer names to the usual ones."""
        rd, old = self.rd, self.rd.version < 20240900
        for one in node[1:]:
            number_, name = int(number(one[0])), str(one[1])
            title = str(one[3]) if len(one) > 3 and not isinstance(one[3], list) and isinstance(one[3], Quoted) else ""
            proper = mod._KNOWN_LAYERS.get(name)
            if proper is None:
                if not old or not 0 <= number_ < len(mod.OLD_NAMES):
                    raise BoardFileError(tr("there is no layer {name}", name=mod._short(name)))
                proper, title = mod.OLD_NAMES[number_], title or name  # (KiCad 5: the copper layers' own names)
            rd.layers[name] = proper
            if title:
                rd.layers.setdefault(title, proper)
            self.board.layers.append(model.Layer(proper, str(one[2]), title, mod.NUMBERS.get(proper, number_)))

    def _title(self, node):
        title = self.board.title
        for one in node[1:]:
            key = one[0]
            if key == "comment":
                title.comments[str(one[1])] = str(one[2])
            elif key in ("title", "date", "company"):
                setattr(title, key, str(one[1]))
            elif key == "rev":
                title.revision = str(one[1])
            else:
                title.extra.append(self.rd.raw(one))

    def _setup(self, node):
        rd, board = self.rd, self.board
        old = rd.version <= OLDEST
        plot = None
        for one in node[1:]:
            key = one[0]
            if key == "pad_to_mask_clearance":
                board.mask_margin = length(one[1])
            elif key == "solder_mask_min_width":
                board.mask_min_width = length(one[1])
            elif key == "pad_to_paste_clearance":
                board.paste_margin = length(one[1])
            elif key == "pad_to_paste_clearance_ratio":
                board.paste_ratio = number(one[1])
            elif key == "aux_axis_origin":
                board.origin = list(mod._pair(one))
            elif key == "grid_origin":
                board.grid_origin = list(mod._pair(one))
            elif key == "stackup":
                self._stackup(one)
            elif key == "tenting":
                sides = _sides(one)
                board.tented = [side for side in ("front", "back") if sides.get(side, True)]
            elif key == "pcbplotparams":
                plot = one
                if rd.version < 20240900:
                    board.setup_extra.append(sexpr.one_line(_new_plot(one)))
                else:
                    board.setup_extra.append(rd.raw(one))
            elif old:
                self.setup.setdefault(key, []).append([str(x) for x in one[1:] if not isinstance(x, list)])
            else:
                board.setup_extra.append(rd.raw(one))
        if rd.version < 20240900 and plot is not None and sexpr.value(plot, "viasonmask") in ("yes", "true"):
            board.tented = []

    def _stackup(self, node):
        rd, board = self.rd, self.board
        for one in node[1:]:
            if one[0] == "copper_finish":
                board.finish = str(one[1])
            elif one[0] != "layer":
                board.setup_extra.append("(stackup %s)" % rd.raw(one))  # no-tr
            else:
                layer = model.StackLayer(name=str(one[1]))
                board.stack.append(layer)
                for part in one[2:]:
                    if part == "addsublayer":  # (more sheets between the same coppers: entries of the same name)
                        layer = model.StackLayer(name=layer.name, kind=layer.kind)
                        board.stack.append(layer)
                        continue
                    if not isinstance(part, list):
                        continue
                    key = part[0]
                    if key == "type":
                        layer.kind = str(part[1])
                    elif key == "thickness":
                        layer.thickness = length(part[1])
                        if "locked" in part[2:]:
                            layer.extra.append("(thickness locked)")  # no-tr
                    elif key == "material":
                        layer.material = str(part[1])
                    elif key in ("epsilon_r", "loss_tangent"):
                        value = number(part[1])
                        setattr(layer, "epsilon" if key == "epsilon_r" else "loss", value)
                        if not value:  # (a nought that is said is not the same as one that is not)
                            layer.extra.append("(%s 0)" % key)
                    elif key == "color":
                        layer.color = str(part[1])
                    else:
                        layer.extra.append(rd.raw(part))

    def _track(self, node, arc):
        rd = self.rd
        out = model.Track(uid="")
        for one in node[1:]:
            if not isinstance(one, list):
                if one == "locked":
                    out.locked = True
                continue
            key = one[0]
            if key == "start":
                out.x1, out.y1 = length(one[1]), length(one[2])
            elif key == "end":
                out.x2, out.y2 = length(one[1]), length(one[2])
            elif key == "mid":
                out.mid = [length(one[1]), length(one[2])]
            elif key == "width":
                out.width = length(one[1])
            elif key == "layer":
                out.layer = rd.layer(one[1])
            elif key == "net":
                out.net = self._net(one)
            elif key == "uuid" or key == "tstamp":
                out.uid = rd.uid(one[1])
            elif key == "locked":
                out.locked = mod._flag(one)
            elif key == "layers":
                names = [rd.layer(x) for x in one[1:]]
                out.layer, out.mask = names[0], len(names) > 1
            elif key == "status":
                pass
            else:
                out.extra.append(rd.raw(one))
        if sexpr.child(node, "start") is None or sexpr.child(node, "end") is None or (arc and out.mid is None):
            raise BoardFileError(tr("a track without its ends"))
        if not out.layer.endswith(".Cu"):
            raise BoardFileError(tr("a track on {layer}, which is no copper", layer=out.layer))
        if out.width < 0:
            raise BoardFileError(tr("a track with a width below zero"))
        out.uid = out.uid or rd.new_uid()
        return out

    def _net(self, node):
        name = self.rd.net(node)
        if name and name not in self.seen:
            self.seen[name] = None
        return name

    def _via(self, node):
        rd = self.rd
        out = model.Via(uid="", drill=0)
        placed = False
        for one in node[1:]:
            if not isinstance(one, list):
                if one in ("blind", "buried", "micro"):
                    out.kind = str(one)
                elif one == "locked":
                    out.locked = True
                elif one != "through":
                    raise BoardFileError(tr("a via of the kind {kind} is not known", kind=mod._short(one)))
                continue
            key = one[0]
            if key == "at":
                out.x, out.y = length(one[1]), length(one[2])
                placed = True
            elif key == "size":
                out.size = length(one[1])
            elif key == "drill":
                out.drill = length(one[1])
            elif key == "layers":
                out.layers = [rd.layer(x) for x in one[1:]]
            elif key == "net":
                out.net = self._net(one)
            elif key == "uuid" or key == "tstamp":
                out.uid = rd.uid(one[1])
            elif key == "free":
                out.free = mod._flag(one)
            elif key == "locked":
                out.locked = mod._flag(one)
            elif key in ("remove_unused_layers", "remove_unused_layer"):
                if mod._flag(one):
                    out.unused_layers = out.unused_layers or "remove"
            elif key == "keep_end_layers":
                if mod._flag(one):
                    out.unused_layers = "keep_ends"
            elif key == "tenting":
                out.tented = _sides(one)
            elif key == "padstack":
                for part in one[1:]:
                    if part[0] == "mode":
                        out.stack_mode = str(part[1])
                    elif part[0] == "layer":
                        name = str(part[1])
                        layer = model.PadLayer(layer=name if name == "Inner" else rd.layer(name))
                        for piece in part[2:]:
                            if piece[0] == "size":
                                layer.width = layer.height = length(piece[1])
                            else:
                                layer.extra.append(rd.raw(piece))
                        out.stack.append(layer)
                    else:
                        out.extra.append("(padstack %s)" % rd.raw(part))  # no-tr
            elif key == "status":
                pass
            else:
                out.extra.append(rd.raw(one))
        if not placed:
            raise BoardFileError(tr("a via without its place"))
        if len(out.layers) != 2 or not all(x.endswith(".Cu") for x in out.layers):
            raise BoardFileError(tr("a via that does not go from one copper layer to another"))
        if out.size < 0 or out.drill < 0:
            raise BoardFileError(tr("a via with a size below zero"))
        if out.kind == "blind" and "F.Cu" not in out.layers and "B.Cu" not in out.layers:
            out.kind = "buried"  # (up to KiCad 9 both are called blind)
        if not out.drill:
            self.no_drill.append(out)
        out.uid = out.uid or rd.new_uid()
        return out

    def result(self):
        rd, board = self.rd, self.board
        self.node = None
        if self.nets_from_table:
            board.nets = list(self.seen)
        else:
            more = {pad.net for part in board.footprints for pad in part.pads}
            more.update(one.net for one in board.zones)
            more.update(one.net for one in board.graphics)
            board.nets = list(self.seen) + sorted(more - set(self.seen) - {""})
        if OLDEST < rd.version < 20231000 and any("(teardrop " in x for one in board.zones for x in one.extra):
            board.extra.insert(0, "(general (legacy_teardrops yes))")  # no-tr (KiCad 7's, which later ones make in another way)
        _sort_copper(board, _used_nets(board))
        rules = None
        if rd.version <= OLDEST:
            rules = _old_rules(self.classes, self.setup)
        if self.no_drill:
            _missing_drills(self.no_drill, rules or model.Rules())
        parts = sorted({name for name in rd.unknown if name in _TOLD})
        for name in parts:
            rd.note(_TOLD[name])
        return Loaded(board, rd.notes, rules)


_TOLD = {
    "generated": tr("The board has length-tuned tracks: their copper is kept, the tuning itself can only be changed in KiCad."),
    "barcode": tr("The board has barcodes: they are kept for KiCad, but not drawn here."),
    "variants": tr("The board has variants of its parts list: they are kept, but not shown here."),
}


def _reference(node):
    for one in node:
        if isinstance(one, list) and len(one) > 2 and one[0] in ("property", "fp_text"):
            if str(one[1]).lower() == "reference" and not isinstance(one[2], list):
                return " (%s)" % one[2]
    return ""


def _sides(node):
    """The sides of a (tenting ...): KiCad 9: the sides that are, KiCad 10: (front yes) (back no); none: not said."""
    out = {}
    if any(isinstance(one, list) for one in node[1:]):
        for one in node[1:]:
            if len(one) > 1 and one[1] in ("yes", "no"):
                out[str(one[0])] = one[1] == "yes"
        return out
    return {side: side in node[1:] for side in ("front", "back")}


# plot settings that later versions no longer have
_GONE = {
    "viasonmask", "excludeedgelayer", "linewidth", "padsonsilk", "svguseinch", "plotreference", "plotvalue", "plotfptext",
    "hpglpenoverlay", "gerberprecision", "plotothertext", "hpglpennumber", "hpglpenspeed", "hpglpendiameter",
}


def _new_plot(node):
    """The plot settings of KiCad 5 to 8 in KiCad 9's words: the layers have other numbers."""
    out = ["pcbplotparams"]
    for one in node[1:]:
        if one[0] in _GONE:
            continue
        if one[0] in ("layerselection", "plot_on_all_layers_selection"):
            bits, found = int(str(one[1]).replace("_", ""), 16), 0
            for index, name in enumerate(mod.OLD_NAMES):
                if bits >> index & 1:
                    found |= 1 << mod.NUMBERS[name]
            digits = "%032x" % found
            out.append([one[0], "0x" + "_".join(digits[n : n + 8] for n in range(0, 32, 8))])
        else:
            out.append([one[0]] + [{"true": "yes", "false": "no"}.get(x, x) for x in one[1:]])
    return out


# ------------------------------------------------------------------------------------------------- KiCad 5's rules
_CLASS = {
    "clearance": "clearance", "trace_width": "track", "via_dia": "via", "via_drill": "via_drill", "uvia_dia": "micro_via",
    "uvia_drill": "micro_via_drill", "diff_pair_width": "pair_width", "diff_pair_gap": "pair_gap",
}
_LIMITS = {"trace_min": "track", "via_min_size": "via", "via_min_drill": "drill", "uvia_min_size": "micro_via",
           "uvia_min_drill": "micro_drill"}


def _old_rules(classes, setup):
    rules = model.Rules()
    found = []
    for node in classes:
        one = model.NetClass(name=str(node[1]))
        if len(node) > 2 and not isinstance(node[2], list) and node[2]:
            one.extra["description"] = str(node[2])
        for part in sexpr.children(node):
            if part[0] in _CLASS:
                setattr(one, _CLASS[part[0]], length(part[1]))
            elif part[0] == "add_net" and one.name != "Default":
                rules.assignments.setdefault(str(part[1]), []).append(one.name)
        found.append(one)
    if found:
        found.sort(key=lambda one: one.name != "Default")
        if found[0].name != "Default":
            found.insert(0, model.NetClass())
        for index, one in enumerate(found[1:]):
            one.priority = index
        rules.classes = found
    for word, field in _LIMITS.items():
        if word in setup:
            setattr(rules, field, length(setup[word][0][0]))
    return rules


def _missing_drills(vias, rules):
    """KiCad 5 wrote a via's hole only where it was not the net class's."""
    classes = {one.name: one for one in rules.classes}
    for via in vias:
        names = rules.assignments.get(via.net) or ["Default"]
        found = classes.get(names[0], rules.classes[0])
        via.drill = found.micro_via_drill if via.kind == "micro" else found.via_drill


# ------------------------------------------------------------------------------------------------- writing
def _used_nets(board):
    """{name: number} of the nets, those that are only used and not listed after the others."""
    names = dict.fromkeys(name for name in board.nets if name)
    for part in board.footprints:
        for pad in part.pads:
            if pad.net not in names:
                names[pad.net] = None
        for zone in part.zones:
            names.setdefault(zone.net)
        for one in part.graphics:
            names.setdefault(one.net)
    for things in (board.tracks, board.vias, board.zones, board.graphics):
        for one in things:
            if one.net not in names:
                names[one.net] = None
    names.pop("", None)
    out = {"": 0}
    out.update((name, index + 1) for index, name in enumerate(names))
    return out


def save(board, rules=None):
    """(the text of a .kicad_pcb file, [sentences for the person]). `rules` go into the .kicad_pro (pro.write)."""
    version = max(mod.VERSION, int(board.source.get("version", 0) or 0))
    nets = _used_nets(board)
    named = version >= mod.NAMED_NETS
    wr = mod.Writing(version, nets, named)
    out = ["(kicad_pcb\n"]

    def put(node):
        out.append(sexpr.write(node, 1))
        out.append("\n")

    put(["version", str(version)])
    put(["generator", Quoted("fission180")])
    put(["generator_version", Quoted(mod._generator_version(board.source, version))])
    general = ["general", ["thickness", mm_text(board.thickness)]]
    extra = [x for x in board.extra if x.startswith("(general ")]
    mod.put(wr, general, extra)
    if not any("legacy_teardrops" in x for x in extra):
        general.append(["legacy_teardrops", "no"])
    put(general)
    words = board.paper.split() or ["A4"]
    put(["paper", Quoted(words[0])] + words[1:])
    title = _title_node(wr, board.title)
    if len(title) > 1:
        put(title)
    put(_layers_node(board))
    put(_setup_node(wr, board))
    for name, value in board.fields.items():
        put(["property", Quoted(name), Quoted(value)])
    if not named:
        for name, index in nets.items():
            put(["net", str(index), Quoted(name)])
    for one in board.footprints:
        put(mod.footprint_node(wr, one, on_board=True))
    wr.inside, wr.seed, wr.count = True, "board", 0
    for one in board.graphics:
        nodes = []
        mod.add(nodes, mod.graphic_node(wr, one))
        for node in nodes:
            if isinstance(node, str):
                out.append("\t%s\n" % node)
            else:
                put(node)
    out += _copper(wr, board)
    for one in board.zones:
        put(mod.zone_node(wr, one))
    for one in board.groups:
        put(mod.group_node(wr, one))
    for text in board.extra:
        if not text.startswith("(general ") and wr.knows(text):
            out.append("\t%s\n" % mod.lines(text))
    out.append(")\n")
    return "".join(out), wr.notes


def write(board, rules=None):
    return save(board, rules)[0]


def _title_node(wr, title):
    node = ["title_block"]
    for key, value in (("title", title.title), ("date", title.date), ("rev", title.revision), ("company", title.company)):
        if value:
            node.append([key, Quoted(value)])
    for key, value in title.comments.items():
        node.append(["comment", key, Quoted(value)])
    return mod.put(wr, node, title.extra)


def _layers_node(board):
    node = ["layers"]
    for one in board.layers or model.default_layers(2):
        if one.name not in mod.NUMBERS:
            raise BoardFileError(tr("there is no layer {name} in KiCad", name=mod._short(one.name)))
        line = [str(mod.NUMBERS[one.name]), Quoted(one.name), one.kind or "user"]
        node.append(line + ([Quoted(one.title)] if one.title else []))
    return node


def _setup_node(wr, board):
    node = ["setup"]
    if board.stack:
        stack, last = ["stackup"], None
        for one in board.stack:
            if last is not None and last[1] == one.name and one.name not in mod.NUMBERS:
                last.append("addsublayer")
                piece = last
            else:
                piece = last = ["layer", Quoted(one.name), ["type", Quoted(one.kind)]]
                stack.append(piece)
            if one.color:
                piece.append(["color", Quoted(one.color)])
            if one.thickness:
                locked = ["locked"] if "(thickness locked)" in one.extra else []
                piece.append(["thickness", mm_text(one.thickness)] + locked)
            if one.material:
                piece.append(["material", Quoted(one.material)])
            if one.epsilon:
                piece.append(["epsilon_r", number_text(one.epsilon)])
            if one.loss:
                piece.append(["loss_tangent", number_text(one.loss)])
            said = {"(epsilon_r 0)": one.epsilon, "(loss_tangent 0)": one.loss, "(thickness locked)": True}
            piece += [x for x in one.extra if not said.get(x) and wr.knows(x)]
        if board.finish:
            stack.append(["copper_finish", Quoted(board.finish)])
        if not any(x.startswith("(stackup (dielectric_constraints") for x in board.setup_extra):
            stack.append(["dielectric_constraints", "no"])
        node.append(stack)
    node.append(["pad_to_mask_clearance", mm_text(board.mask_margin)])
    if board.mask_min_width:
        node.append(["solder_mask_min_width", mm_text(board.mask_min_width)])
    if board.paste_margin:
        node.append(["pad_to_paste_clearance", mm_text(board.paste_margin)])
    if board.paste_ratio:
        node.append(["pad_to_paste_clearance_ratio", number_text(board.paste_ratio)])
    node.append(_tenting(wr, {side: side in board.tented for side in ("front", "back")}))
    if any(board.origin):
        node.append(["aux_axis_origin", mm_text(board.origin[0]), mm_text(board.origin[1])])
    if any(board.grid_origin):
        node.append(["grid_origin", mm_text(board.grid_origin[0]), mm_text(board.grid_origin[1])])
    return mod.put(wr, node, board.setup_extra)


def _tenting(wr, sides, one=False):
    if wr.version >= 20250210:
        words = {True: "yes", False: "no", None: "none"}
        return ["tenting"] + [[side, words[sides.get(side)]] for side in ("front", "back")]
    return ["tenting"] + ([side for side in ("front", "back") if sides.get(side)] or ["none"])


def _track_key(nets, one):
    return nets[one.net], mod.NUMBERS[one.layer], 0 if one.mid is None else 2, one.uid


def _via_key(nets, one):
    return nets[one.net], mod.NUMBERS[one.layers[0]], 1, one.uid


def _sort_copper(board, nets):
    board.tracks.sort(key=lambda one: _track_key(nets, one))
    board.vias.sort(key=lambda one: _via_key(nets, one))


def _copper(wr, board):
    """The texts of the tracks and vias in KiCad's own order: by net, layer, kind and uuid."""
    rows = [_track_key(wr.nets, one) + (index, one) for index, one in enumerate(board.tracks)]
    rows += [_via_key(wr.nets, one) + (index, one) for index, one in enumerate(board.vias)]
    rows.sort(key=lambda row: row[:5])
    out = []
    for _net, _layer, kind, uid, _index, one in rows:
        uid = uid or str(wr.uid("")[1])
        out.append(_via_text(wr, board, one, uid) if kind == 1 else _track_text(wr, one, uid))
    return out


def _track_text(wr, one, uid):
    # no-tr: begin
    mid = "\t\t(mid %s %s)\n" % (mm_text(one.mid[0]), mm_text(one.mid[1])) if one.mid is not None else ""
    layer = '(layers "%s" "%s.Mask")' % (one.layer, one.layer[0]) if one.mask else '(layer "%s")' % one.layer
    return "\t(%s\n\t\t(start %s %s)\n%s\t\t(end %s %s)\n\t\t(width %s)\n%s\t\t%s\n%s\t\t%s\n\t\t(uuid %s)\n\t)\n" % (
        "segment" if one.mid is None else "arc", mm_text(one.x1), mm_text(one.y1), mid, mm_text(one.x2), mm_text(one.y2),
        mm_text(one.width), "\t\t(locked yes)\n" if one.locked else "", layer,
        "".join("\t\t%s\n" % x for x in one.extra if wr.knows(x)), sexpr.one_line(wr.net(one.net)), sexpr.quote(uid),
    )
    # no-tr: end


def _via_text(wr, board, one, uid):
    node = ["via"]
    if one.kind != "through":
        node.append("blind" if one.kind == "buried" and wr.version < 20250501 else one.kind)
    node += [["at", mm_text(one.x), mm_text(one.y)], ["size", mm_text(one.size)], ["drill", mm_text(one.drill)]]
    node.append(["layers"] + [Quoted(x) for x in one.layers])
    if one.unused_layers:
        node += [["remove_unused_layers", "yes"], ["keep_end_layers", "yes" if one.unused_layers == "keep_ends" else "no"]]
    if one.locked:
        node.append(["locked", "yes"])
    if one.free:
        node.append(["free", "yes"])
    if one.tented:
        sides = one.tented
        if wr.version < 20250210:
            sides = {side: sides.get(side, side in board.tented) for side in ("front", "back")}
        node.append(_tenting(wr, sides))
    if one.stack_mode:
        node.append(mod._stack_node(wr, one))
    mod.put(wr, node, one.extra)
    node += [wr.net(one.net), ["uuid", Quoted(uid)]]
    return sexpr.write(node, 1) + "\n"
