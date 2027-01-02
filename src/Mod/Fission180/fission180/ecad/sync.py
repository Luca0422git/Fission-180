# SPDX-License-Identifier: LGPL-2.1-or-later
"""Keeps the board in step with the schematic: footprints, values and nets go to the board, names come back.

board_from_schematic(design) says what would change (Changes, sentences to show); Changes.apply() does it. Doing it twice
changes nothing the second time. A footprint finds its part by `path` (the symbol's uid), then by its reference. What a
person did on the board stays: places, turns, sides, locks, tracks.

follow(design) is what happens after an edit of the schematic: the same, and the copper of nets that are gone goes too."""

import functools
import math
from collections import Counter
from dataclasses import dataclass, field

from . import annotate, board_ops, netlist, parts, place
from . import model as m
from ..i18n import tfmt, tjoin, tr, trn

GAP = 1_000_000  # between parts that wait
AWAY = 5_000_000  # from the outline


@dataclass
class Change:
    """`kind`: "add", "remove", "replace" (another package), "rename", "value", "fields", "nets", "problem" (nothing is
    done: the text says what is missing), and back to the schematic: "reference", "value", "footprint"."""

    kind: str
    reference: str
    text: str
    uid: str = ""
    do: object = field(default=None, repr=False, compare=False)


@dataclass
class Changes:
    design: object = field(repr=False, default=None)
    changes: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    added: list = field(default_factory=list)  # after apply(): the things themselves
    changed: list = field(default_factory=list)
    removed: list = field(default_factory=list)
    nets: dict = field(default_factory=dict)  # {old net name: new} of the copper
    _last: list = field(default_factory=list, repr=False)
    done: bool = False

    def __bool__(self):
        return any(one.kind != "problem" for one in self.changes)

    def __len__(self):
        return len([one for one in self.changes if one.kind != "problem"])

    @property
    def touched(self):
        """Something of the board or the rules is another now (or will be, after apply())."""
        return bool(self) or bool(self._last)

    @property
    def problems(self):
        return [one.text for one in self.changes if one.kind == "problem"]

    @property
    def texts(self):
        return [one.text for one in self.changes]

    def of(self, kind):
        return [one for one in self.changes if one.kind == kind]

    def _add(self, kind, reference, text, do=None, uid=""):
        self.changes.append(Change(kind, reference, text, uid, do))

    def apply(self):
        """Does all of it (once)."""
        if not self.done:
            self.done = True
            for one in self.changes:  # (added and removed first: the nets after them)
                if one.do is not None:
                    one.do()
            for one in self._last:
                one()
            if self.added or self.changed or self.removed:
                board_ops.stale(self.design)
        return self


def finder(design, footprints):
    """A function that gives the library's Footprint for "library:name"."""
    from .sch_ops import find_footprint

    if callable(footprints):
        return lambda name: find_footprint([design.library], name) or footprints(name)
    shelves = [design.library] + list(footprints or ())
    if footprints is None:
        shelves.append(parts.library())
    return lambda name: find_footprint(shelves, name)


# ---------------------------------------------------------------------------------------------- schematic -> board
def board_from_schematic(design, footprints=None, nets=None, remove=True, replace=True):
    """What would change on the board: Changes, nothing is done yet. `footprints`: the libraries to look in besides the
    design's own (a list of Library, or a function name -> Footprint; None: Fission 180's). `remove`: footprints whose part is gone
    from the schematic; those that never had one (a hole, a logo) stay. `replace`: a part that has another package now."""
    nets = nets or netlist.build(design.schematic)
    find, board = finder(design, footprints), design.board
    out = Changes(design)
    matched, taken_ = _match(nets, board)
    waiting = []
    for reference, part in nets.parts.items():
        if not part.on_board:
            continue
        if not annotate.is_numbered(reference) and ("?" in reference or reference not in matched):  # (an EAGLE part may be called "PWR")
            out._add("problem", reference, tr("{part} has no number yet: number the parts first.", part=reference))
            continue
        old = matched.get(reference)
        if not part.footprint:
            if old is None:
                out._add("problem", reference, tr("{part} has no footprint: it cannot go on the board.", part=reference))
            else:
                _values(out, nets, part, old)
            continue
        if old is None:
            found = find(part.footprint)
            if found is None:
                out._add("problem", reference, tr("{part}: the footprint {footprint} is in no library here.", part=reference, footprint=part.footprint))
                continue
            new = _made(found, part)
            waiting.append((part, new))
            out._add("add", reference, tr("Add {part} ({part_value}, {footprint})", part=reference, part_value=part.value, footprint=found.name), _adder(out, board, new), new.uid)
            _values(out, nets, part, new, quiet=True)
        elif replace and old.id != part.footprint and old.name != part.footprint:
            found = find(part.footprint)
            if found is None:
                text = tr("{part}: the footprint {footprint} is in no library here: {old} stays.", part=reference, footprint=part.footprint, old=old.name)
                out._add("problem", reference, text)
                _values(out, nets, part, old)
                continue
            new = _swapped(found, part, old, board.copper)
            text = tr("{part}: {new} instead of {old}", part=reference, new=found.name, old=old.name)
            out._add("replace", reference, text, _swapper(out, board, old, new), old.uid)
            _values(out, nets, part, new, quiet=True)
        else:
            _values(out, nets, part, old)
    if remove:
        for one in board.footprints:
            if id(one) in taken_ or one.board_only or not one.path:
                continue
            out._add("remove", one.reference, tr("Remove {part}", part=one.reference or one.name), _remover(out, board, one), one.uid)
    _set_waiting(design, waiting)
    _classes(out, nets, design, _nets(out, nets, board, matched))
    return out


def matches(nets, board):
    """{reference: the BoardFootprint that stands for this part of the netlist now} (the rule check asks this too)."""
    return _match(nets, board)[0]


def _match(nets, board):
    """({reference: BoardFootprint}, {id of a matched one})."""
    by_path, by_reference = {}, {}
    for one in board.footprints:
        if one.path:
            by_path.setdefault(one.path, one)
        by_reference.setdefault(one.reference.lower(), []).append(one)
    matched, taken_ = {}, set()
    for reference, part in nets.parts.items():
        for path in [part.path] + part.paths:
            one = by_path.get(path)
            if one is not None and id(one) not in taken_:
                matched[reference] = one
                taken_.add(id(one))
                break
    known = {path for part in nets.parts.values() for path in part.paths}
    for reference, part in nets.parts.items():
        if reference not in matched:
            for one in by_reference.get(reference.lower(), ()):
                if id(one) not in taken_ and one.path not in known and not one.board_only:
                    matched[reference] = one
                    taken_.add(id(one))
                    break
    return matched, taken_


def twice(nets):
    """[reference] of the parts whose name two symbols have: the board has one of them only."""
    out = []
    for reference, part in nets.parts.items():
        there = [unit for _use, _symbol, unit in part.placed]
        if len(set(there)) < len(there) and annotate.is_numbered(reference):
            out.append(reference)
    return out


def differences(design, nets=None):
    """What a board made now would do otherwise than its schematic says: [sentence], [] when it is the same circuit. Pads that hang
    together are compared, not what the nets are called; a part is on the board, and in the package that the parts list buys."""
    nets = nets or netlist.build(design.schematic)
    out, matched = [], matches(nets, design.board)
    out += [tr("Two parts of the schematic are called {part}: only one of them can be on the board.", part=reference) for reference in twice(nets)]
    pins = {name: len(many) for name, many in nets.nets.items()}
    there = {}  # {the board's net: Counter of the schematic's}
    pads = []
    for reference, part in nets.parts.items():
        if not part.on_board:
            continue
        one = matched.get(reference)
        if one is None:
            out.append(tr("{part} ({part_value}) is in the schematic, but not on the board.", part=reference, part_value=part.value or tr("no value")))
            continue
        wanted = part.footprint.rsplit(":", 1)[-1]
        if wanted and wanted != one.name.rsplit(":", 1)[-1]:
            out.append(tr("{part} is a {footprint} on the board; the schematic asks for {wanted}.", part=reference, footprint=one.name, wanted=wanted))
        mine = {}
        for pad in one.pads:
            if pad.number:
                mine.setdefault(pad.number, []).append(pad.net)
        for number, _name, _kind in part.pins:
            net = nets.pads.get((reference, number), "")
            if number not in mine:
                if pins.get(net, 0) > 1:
                    out.append(tr("{part} has no pad {number}, which the schematic joins to {net}.", part=reference, number=number, net=net))
                continue
            for name in dict.fromkeys(mine[number]):
                if net and (name or pins.get(net, 0) > 1):
                    pads.append((reference, number, name, net))
                    if name:
                        there.setdefault(name, Counter())[net] += 1
    main = {name: max(many, key=lambda net: (many[net], net == name, net)) for name, many in there.items()}
    parts_of = {}
    for reference, number, name, net in pads:
        if not name:
            out.append(tr("Pad {number} of {part} is on no net; the schematic joins it to {net}.", number=number, part=reference, net=net))
        elif main[name] != net:
            out.append(tr("Pad {number} of {part} is on {other}; the schematic joins it to {net}.", number=number, part=reference, other=name, net=net))
        elif pins.get(net, 0) > 1:
            parts_of.setdefault(net, {})[name] = True
    out += [tr("{net} is one net in the schematic and {count} on the board: {names}.", net=net, count=len(names), names=", ".join(names))
            for net, names in parts_of.items() if len(names) > 1]
    return out


def _adder(out, board, new):
    def do():
        board.footprints.append(new)
        out.added.append(new)

    return do


def _swapper(out, board, old, new):
    def do():
        board.footprints[next(i for i, one in enumerate(board.footprints) if one is old)] = new
        out.changed.append(new)

    return do


def _remover(out, board, one):
    def do():
        board.footprints[:] = [other for other in board.footprints if other is not one]
        for group in board.groups:
            if one.uid in group.members:
                group.members.remove(one.uid)
        out.removed.append(one)

    return do


def on_board(found, x=0, y=0, angle=0, side="front", copper=m.COPPER_2):
    """A library Footprint as a BoardFootprint of its own (new uids), turned over when it goes on the back."""
    made = m.BoardFootprint.from_dict(found.copy().to_dict())
    for one in made.pads + made.graphics + made.fields + made.zones:
        one.uid = m.new_uid()
    if side == "back":
        board_ops.turn_over(made, copper)
    made.x, made.y, made.angle = x, y, angle
    return made


def _made(found, part):
    new = on_board(found)
    _name(new, part.footprint)
    m.set_field(new, "Reference", part.reference)
    for name in ("Reference", "Value"):
        one = m.find_field(new, name)
        if one is None or not one.layer:
            one = m.set_field(new, name, "")
            one.layer, one.hidden = ("F.SilkS" if name == "Reference" else "F.Fab"), False
            x1, y1, x2, y2 = box_of(new)
            one.x, one.y = (x1 + x2) // 2 - new.x, (y1 - 1_000_000 if name == "Reference" else y2 + 1_000_000) - new.y
            one.style.height = one.style.width = 1_000_000
            one.style.thickness = 150_000
    m.set_field(new, "Reference", part.reference)
    return new


def _name(new, footprint):
    if ":" in footprint:
        new.library, new.name = footprint.split(":", 1)
    else:
        new.name = footprint


def _swapped(found, part, old, copper):
    """The new package where the old one was; its own fields' texts stay where they were put."""
    new = on_board(found, old.x, old.y, old.angle, old.side, copper)
    _name(new, part.footprint)
    new.uid, new.locked, new.path, new.fitted = old.uid, old.locked, old.path, old.fitted
    for one in old.fields:
        there = m.find_field(new, one.name)
        if there is None:
            new.fields.append(one.copy())
        else:
            there.value = one.value
    nets = {pad.number: pad.net for pad in old.pads}
    for pad in new.pads:
        pad.net = nets.get(pad.number, "")
    return new


def _values(out, nets, part, one, quiet=False):
    """What the schematic says of a part, put on its footprint; the differences are said unless `quiet` (a new one)."""
    reference = part.reference

    def change(kind, text, do):
        if quiet:
            do()
        else:
            out._add(kind, reference, text, _then(out, one, do), one.uid)

    if one.reference != reference:
        change("rename", tr("{old} is called {new} now", old=one.reference, new=reference), lambda: m.set_field(one, "Reference", reference))
    if one.value != part.value:
        change("value", tr("{part}: value {new} instead of {old}", part=reference, new=part.value or tr("(none)"), old=one.value or tr("(none)")),
               lambda: m.set_field(one, "Value", part.value))
    if one.path != part.path:
        change("fields", tr("{part}: joined with its symbol", part=reference), lambda: setattr(one, "path", part.path))
    wanted = {"sheet_name": part.sheet_name, "sheet_file": part.sheet_file, "fitted": part.fitted, "in_bom": part.in_bom,
              "in_positions": part.in_positions}
    other = {key: value for key, value in wanted.items() if getattr(one, key) != value}
    texts = dict(part.fields, Datasheet=part.datasheet, Description=part.description)
    texts = {key: value for key, value in texts.items() if value != m.field_value(one, key) and key not in ("Reference", "Value")}
    if other or texts:
        def more():
            for key, value in other.items():
                setattr(one, key, value)
            for key, value in texts.items():
                made = m.set_field(one, key, value)
                made.layer = made.layer or ("F.Fab" if one.side == "front" else "B.Fab")

        words = [_WORDS[key] for key in other] + sorted(texts)
        change("fields", tfmt("{part}: {fields}", part=reference, fields=tjoin(", ", words)), more)


_WORDS = {"sheet_name": tr("its sheet's name"), "sheet_file": tr("its sheet's file"), "fitted": tr("fitted or not"), "in_bom": tr("in the parts list or not"),
          "in_positions": tr("in the placing file or not")}


def _then(out, one, do):
    def all_of_it():
        do()
        if not any(one is other for other in out.changed + out.added):
            out.changed.append(one)

    return all_of_it


def _nets(out, nets, board, matched):
    """The nets of the pads, then of the copper that was on them."""
    gone, moves = [], {}
    kinds = {(ref, number): (kind, name) for pins in nets.nets.values() for ref, number, kind, name in pins}
    replaced = {one.reference: one for one in out.changes if one.kind in ("replace", "add")}
    for reference, one in matched.items():
        todo = []
        for pad in one.pads:
            want = nets.pads.get((reference, pad.number), "") if pad.number else ""
            kind, name = kinds.get((reference, pad.number), ("", ""))
            if pad.net:
                moves.setdefault(pad.net, Counter())[want] += 1
            if (pad.net, pad.pin_kind, pad.pin_name) != (want, kind, name):
                todo.append((pad, want, kind, name))
        nets_differ = [(pad, want) for pad, want, _k, _n in todo if pad.net != want]
        if reference in replaced:
            continue
        if todo:
            def do(todo=todo):
                for pad, want, kind, name in todo:
                    pad.net, pad.pin_kind, pad.pin_name = want, kind, name

            # (the pads that change their nets: "R1: pad 1 to GND, 2 to nothing and 3 more")
            pads = tjoin(", ", [tr("{pad} to {net}", pad=pad.number, net=want) if want else tr("{pad} to nothing", pad=pad.number) for pad, want in nets_differ[:4]])
            if len(nets_differ) > 4:
                text = tr("{part}: pad {pads} and {count} more", part=reference, pads=pads, count=len(nets_differ) - 4)
            else:
                text = tr("{part}: pad {pads}", part=reference, pads=pads) if nets_differ else tr("{part}: what its pins do", part=reference)
            out._add("nets", reference, text, _then(out, one, do), one.uid)

    def new_ones():
        for one in board.footprints:
            if one.reference in replaced:
                for pad in one.pads:
                    pad.net = nets.pads.get((one.reference, pad.number), "") if pad.number else ""
                    pad.pin_kind, pad.pin_name = kinds.get((one.reference, pad.number), ("", ""))

    if replaced:
        out._last.append(new_ones)
    copper = board.tracks + board.vias + board.zones + [g for g in board.graphics if g.net]
    used = {one.net for one in copper if one.net}
    for net in sorted(used):
        if net in nets.nets:
            continue
        found = [(count, name) for name, count in moves.get(net, {}).items() if name]
        if found:
            best = max(found, key=lambda one: (one[0], -len(one[1])))[1]
            out.nets[net] = best

            def rename(net=net, best=best):
                for one in copper:
                    if one.net == net:
                        one.net = best
                        out.changed.append(one)

            out._add("nets", "", tr("The net {old} is called {new} now", old=net, new=best), rename)
        else:
            gone.append(net)
    out.gone = gone
    wanted = [name for name in nets.nets] + [name for name in gone]
    if set(board.nets) != set(wanted):
        def names():
            board.nets = wanted

        out._last.append(names)
    return {net: max(found, key=lambda one: (one[0], -len(one[1])))[1] for net, found in (
        (net, [(count, name) for name, count in many.items() if name]) for net, many in moves.items() if net not in nets.nets) if found}


def _classes(out, nets, design, renamed):
    """The net classes that flags on the sheets give (Netlist.classes) into the board's rules, and what the rules say of a net that is
    called otherwise now. `design.extra["flagged_classes"]` holds what came from flags: only that goes when a flag goes."""
    rules = design.rules
    before, now = design.extra.get("flagged_classes", {}), {net: list(names) for net, names in nets.classes.items()}
    wanted = {net: list(names) for net, names in rules.assignments.items()}
    for net, names in before.items():
        if net in wanted:
            wanted[net] = [name for name in wanted[net] if name not in names]
    for net, name in renamed.items():
        if wanted.get(net):
            wanted.setdefault(name, []).extend(one for one in wanted[net] if one not in wanted[name])
            del wanted[net]
    for net, names in now.items():
        wanted[net] = names + [one for one in wanted.get(net, []) if one not in names]
    wanted = {net: names for net, names in wanted.items() if names}
    if wanted == rules.assignments and before == now:
        return
    known = {one.name for one in rules.classes}
    for net in sorted(set(wanted) | set(rules.assignments)):
        old, new = rules.assignments.get(net, []), wanted.get(net, [])
        if old != new and net not in renamed:
            out._add("nets", "", tr("The net {net} is in the net class {name}", net=net, name=functools.reduce(lambda one, two: tr("{one} and {two}", one=one, two=two), new or [rules.classes[0].name])))
        for name in new:
            if name not in known and name not in old:
                out._add("problem", "", tr("The net {net} is flagged with the net class {name}, which is not among the rules.", net=net, name=name))

    def do():
        rules.assignments = wanted
        design.extra.pop("flagged_classes", None)
        if now:
            design.extra["flagged_classes"] = now
        board_ops.stale(design)

    out._last.append(do)


def follow(design, footprints=None, nets=None):
    """After an edit of the schematic: the board is brought along, and tracks and vias of nets that are no more are taken away.
    Pours of such a net stay without a net (an area a person drew). Changes.notes: one sentence of what went."""
    out = board_from_schematic(design, footprints, nets).apply()
    board, gone = design.board, set(out.gone)
    if gone:
        tracks = [one for one in board.tracks if one.net in gone]
        vias = [one for one in board.vias if one.net in gone]
        board.tracks[:] = [one for one in board.tracks if one.net not in gone]
        board.vias[:] = [one for one in board.vias if one.net not in gone]
        out.removed += tracks + vias
        for one in board.zones + board.graphics:
            if one.net in gone:
                one.net = ""
                out.changed.append(one)
        board.nets = [name for name in board.nets if name not in gone]
    parts = [one.reference or one.name for one in out.removed if isinstance(one, m.BoardFootprint)]
    tracks = sum(1 for one in out.removed if isinstance(one, m.Track))
    vias = sum(1 for one in out.removed if isinstance(one, m.Via))
    went = parts[:6] + ([trn("{n} more part", "{n} more parts", len(parts) - 6)] if len(parts) > 6 else [])
    went += [trn("{n} trace", "{n} traces", tracks)] if tracks else []
    went += [trn("{n} via", "{n} vias", vias)] if vias else []
    if went:
        text = went[0] if len(went) == 1 else tr("{names} and {last}", names=tjoin(", ", went[:-1]), last=went[-1])
        out.notes.append(m.Fact(tr("{things} removed from the board.", things=text)))
    return out


# ------------------------------------------------------------------------------------------- where new parts wait
def box_of(one):
    """The box (x1, y1, x2, y2) of a footprint on the board: its courtyard, else its pads and drawings."""
    matrix = place.footprint_matrix(one)
    yard = [p for g in one.graphics if g.layer.endswith(".CrtYd") for p in _spots(g)]
    if not yard:
        yard = [p for g in one.graphics if g.kind not in ("text", "textbox", "other") for p in _spots(g)]
        for pad in one.pads:
            r = math.hypot(max(pad.width, pad.drill), max(pad.height, pad.drill_height)) / 2 if pad.angle % 90 else 0
            w, h = (pad.width, pad.height) if pad.angle % 180 == 0 else (pad.height, pad.width)
            w, h = (r, r) if r else (max(w, pad.drill) / 2, max(h, pad.drill) / 2)
            yard += [(pad.x - w, pad.y - h), (pad.x + w, pad.y + h)]
    if not yard:
        return one.x - GAP, one.y - GAP, one.x + GAP, one.y + GAP
    xs, ys = [p[0] for p in yard], [p[1] for p in yard]
    corners = [(x, y) for x in (min(xs), max(xs)) for y in (min(ys), max(ys))]
    spots = [place.apply(matrix, x, y) for x, y in corners]
    return min(p[0] for p in spots), min(p[1] for p in spots), max(p[0] for p in spots), max(p[1] for p in spots)


def _spots(g):
    if g.kind == "circle" and len(g.points) == 2:
        (cx, cy), (px, py) = g.points
        r = math.hypot(px - cx, py - cy)
        return [(cx - r, cy - r), (cx + r, cy + r)]
    return [tuple(p) for p in g.points]


def outline_box(board):
    """The box of what is drawn on Edge.Cuts, None without an outline."""
    spots = [p for g in board.graphics if g.layer == "Edge.Cuts" for p in _spots(g)]
    for one in board.footprints:
        matrix = place.footprint_matrix(one)
        spots += [place.apply(matrix, *p) for g in one.graphics if g.layer == "Edge.Cuts" for p in _spots(g)]
    if not spots:
        return None
    return min(p[0] for p in spots), min(p[1] for p in spots), max(p[0] for p in spots), max(p[1] for p in spots)


def _set_waiting(design, waiting):
    """Sets the new parts left of the outline, sheet by sheet, in rows, none on another."""
    if not waiting:
        return
    outline = outline_box(design.board)
    right, y = (outline[0] - AWAY, outline[1]) if outline else (-AWAY, 0)
    obstacles = [box_of(one) for one in design.board.footprints]
    sheets = {}
    for part, new in waiting:
        sheets.setdefault(part.sheet_name, []).append((part, new))
    for name in sheets:
        many = [(new, box_of(new)) for _part, new in sheets[name]]
        area = sum((b[2] - b[0] + GAP) * (b[3] - b[1] + GAP) for _new, b in many)
        wide = max(max(b[2] - b[0] for _new, b in many), int(math.sqrt(area) * 1.4))
        rows, row, x, high, total = [], [], 0, 0, 0
        for new, b in many:
            if row and x + b[2] - b[0] > wide:
                rows.append((row, total))
                total += high + GAP
                row, x, high = [], 0, 0
            row.append((new, b, x))
            x += b[2] - b[0] + GAP
            high = max(high, b[3] - b[1])
        rows.append((row, total))
        total += high
        left = right - wide
        while True:  # below what waits there already
            hit = [o for o in obstacles if o[0] < right + GAP and o[2] > left - GAP and o[1] < y + total + GAP and o[3] > y - GAP]
            if not hit:
                break
            y = max(o[3] for o in hit) + GAP
        for row, down in rows:
            for new, b, x in row:
                new.x, new.y = _grid(left + x - b[0]), _grid(y + down - b[1])
        y += total + 3 * GAP


def _grid(value, step=100_000):
    return int(round(value / step)) * step


# ---------------------------------------------------------------------------------------------- board -> schematic
def schematic_from_board(design, nets=None):
    """What the board calls differently (KiCad's back-annotation): references, values and packages changed there go into the
    schematic. Changes, nothing done yet. Nets are the schematic's: a difference there is a "problem"."""
    nets = nets or netlist.build(design.schematic)
    out = Changes(design)
    matched, _taken = _match(nets, design.board)
    names = Counter(one.reference.lower() for one in matched.values())
    for reference, one in matched.items():
        part = nets.parts[reference]
        placed = part.placed

        def write(name, value, placed=placed):
            for _use, symbol, _unit in placed:
                old = m.find_field(symbol, name)
                if old is None:
                    m.set_field(symbol, name, value, x=symbol.x, y=symbol.y)
                else:
                    old.value = value
                out.changed.append(symbol)

        if one.reference and one.reference != reference:
            other = matched.get(one.reference)
            if names[one.reference.lower()] > 1 or (one.reference in nets.parts and (other is None or other.reference == one.reference)):
                out._add("problem", reference, tr("{part} cannot be called {name}: that name is taken.", part=reference, name=one.reference))
            elif not annotate.is_numbered(one.reference):
                out._add("problem", reference, tr("{name} is no name with a number: {part} stays.", name=one.reference, part=reference))
            else:
                def rename(new=one.reference, placed=placed):
                    for use, symbol, unit in placed:
                        annotate.set_reference(design.schematic, symbol, use.path, new, unit)
                        out.changed.append(symbol)

                out._add("reference", reference, tr("{old} is called {new} now", old=reference, new=one.reference), rename, one.uid)
        if one.value != part.value:
            text = tr("{part}: value {new} instead of {old}", part=reference, new=one.value or tr("(none)"), old=part.value or tr("(none)"))
            out._add("value", reference, text, lambda v=one.value, w=write: w("Value", v), one.uid)
        if one.id != part.footprint and one.name != part.footprint:
            text = tr("{part}: footprint {new} instead of {old}", part=reference, new=one.id, old=part.footprint or tr("(none)"))
            out._add("footprint", reference, text, lambda v=one.id, w=write: w("Footprint", v), one.uid)
        wrong = [pad.number for pad in one.pads if pad.number and _other_net(pad.net, nets.pads.get((reference, pad.number), ""))]
        if wrong:
            text = tr("{part}: pad {pads} is on another net on the board; nets are changed in the schematic.", part=reference, pads=", ".join(sorted(set(wrong))[:5]))
            out._add("problem", reference, text)
    return out


def _other_net(board, schematic):
    """Two names a person gave that are not the same (one the program made up changes with the parts' names)."""
    made_up = ("Net-(", "unconnected-(")
    return board != schematic and not (board.startswith(made_up) and (not schematic or schematic.startswith(made_up)))


def update(design, footprints=None):
    """board_from_schematic, done."""
    return board_from_schematic(design, footprints).apply()
