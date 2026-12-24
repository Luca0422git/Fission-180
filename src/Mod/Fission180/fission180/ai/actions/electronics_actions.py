# SPDX-License-Identifier: LGPL-2.1-or-later
"""The actions of the ELECTRONICS workspace's AI tools (catalog/electronics_tools.py). A schematic and a board are changed
by lists of operations (ecad/script_sch.py, ecad/script_board.py) inside electronics.edit(): one undo step, all of them or
none; the editors' windows follow by themselves. Needs no window."""

import os
import sys

from ... import log
from ...ecad import auto_place, board_ops, netlist, parts, sch_ops, script, script_board, script_sch, units
from ...ecad import model as m
from ..executor import UserError, bridge_core, json_result
from . import action
from .document_actions import _check_overwrite

mm = script.mm
MOST = 200  # parts, nets or findings told in one answer


def _elec():
    from ... import electronics

    return electronics


def the_design(ctx, ident=None):
    """The electronics design a call means: the one named, else the only one."""
    doc = ctx.need_doc()
    found = _elec().designs(doc)
    if not found:
        raise UserError("This design has no electronics yet: electronics_design starts it (action new).")
    if not ident:
        if len(found) == 1:
            return found[0]
        raise UserError("There are %d electronics designs (%s): say which with design." % (
            len(found), ", ".join(o.Label for o in found)))
    for test in (lambda o: ident in (o.Label, o.Name), lambda o: o.Label.lower() == ident.lower()):
        hits = [o for o in found if test(o)]
        if len(hits) == 1:
            return hits[0]
    raise UserError("There is no electronics design %r here; there is %s." % (ident, ", ".join(o.Label for o in found)))


def _script(ctx, module, args):
    """Runs the operations of a call: (the electronics design, the report)."""
    obj = the_design(ctx, args.get("design"))
    electronics = _elec()
    if module is script_sch:
        from ... import electronics_my_library

        try:
            electronics_my_library.prepare(electronics.read(obj), [op.get("part") for op in args["ops"] if isinstance(op, dict)])
        except ValueError as exc:
            raise UserError("Not done: %s. Nothing was changed." % str(exc).rstrip("."))

    def work():
        try:
            with electronics.edit(obj, ctx.title) as design:
                return module.run(design, args["ops"]).report()
        except script.Refused as exc:
            where = "ops[%d] (%s): " % (exc.at, args["ops"][exc.at].get("do")) if exc.at is not None else ""
            raise UserError("Not done: %s%s. Nothing was changed." % (where, str(exc).rstrip(".")))
        except electronics.ElectronicsError as exc:
            raise UserError("Not done: %s" % exc)

    return obj, ctx.change(work)


# ------------------------------------------------------------------------------------------------------ the design
@action("electronics_design")
def electronics_design(ctx, args):
    what = args.get("action", "new")
    electronics = _elec()
    if what == "rename":
        obj = the_design(ctx, args.get("design"))
        old = obj.Label
        if not str(args.get("name") or "").strip():
            raise UserError("Not done: %s needs a name." % old)
        ctx.change(lambda: electronics.rename(obj, args["name"]))
        return bridge_core.result("%s is called %s now." % (old, obj.Label))
    if what == "delete":
        obj = the_design(ctx, args.get("design"))
        old = obj.Label
        ctx.change(lambda: electronics.remove(obj))
        return bridge_core.result("%s is deleted, with its 3D board when it had one. Undo brings it back." % old)
    design, told = None, {}
    if what == "open":
        design, told = _opened(ctx, args)
    doc = ctx.need_doc(create=True)
    names = {o.Label for o in electronics.designs(doc)}
    name = args.get("name") or (design.name if design is not None else "") or "Electronics"
    if args.get("name") in names:
        raise UserError("There is an electronics design %s already: give another name, or go on with that one." % name)
    base, n = name, 2
    while name in names:
        name, n = "%s %d" % (base, n), n + 1
    obj = ctx.change(lambda: electronics.create(doc, name, args.get("layers", 2), design))
    made = electronics.read(obj)
    if what == "new":
        return bridge_core.result(
            "%s is there: an empty schematic and an empty board with %d copper layers. Next: electronics_schematic with the "
            "parts and their nets." % (obj.Label, len(made.board.copper)))
    told = dict({"name": obj.Label}, **told)
    told.update(_summary(made))
    return json_result(told, "It is open as %s. The files themselves stay as they are." % obj.Label)


def _opened(ctx, args):
    path = ctx.full_path(args["path"])
    if not os.path.exists(path):
        raise UserError("There is no file %s." % path)
    from ...ecad import files

    try:
        design, report = files.read(path)  # (KiCad's and EAGLE's)
    except files.FileError as exc:
        raise UserError("%s could not be opened: %s" % (os.path.basename(path), exc))
    return design, {"notes": report.notes[:40]} if report.notes else {}


# ------------------------------------------------------------------------------------------------------ reading
def _summary(design):
    nets = netlist.build(design.schematic)
    board = design.board
    out = {
        "parts": len(nets.parts),
        "nets": len([n for n in nets.nets if not n.rsplit("/", 1)[-1].startswith("unconnected-(")]),
        "sheets": len(design.schematic.sheets),
        "open_pins": script_sch.open_pins(nets)[:40],
        "board": {"outline": script_board.size(design), "layers": list(board.copper), "parts": len(board.footprints),
                  "tracks": len(board.tracks), "vias": len(board.vias),
                  "pours": len([z for z in board.zones if z.keepout is None])},
    }
    outside = script_board.outside_board(design)
    if outside:
        out["board"]["outside_the_board"] = outside[:60]
    left = script_board.open_connections(design)
    if left is not None:
        out["not_routed"] = left
    without = [r for r, part in nets.parts.items() if not part.footprint and part.on_board]
    if without:
        out["without_a_footprint"] = without
    return out


def _wanted(design, nets, args):
    refs = args.get("refs")
    if refs:
        known = {r.lower(): r for r in list(nets.parts) + [f.reference for f in design.board.footprints if f.reference]}
        missing = [r for r in refs if r.lower() not in known]
        if missing:
            raise UserError("There is no part %s%s." % (missing[0], script.near(missing[0], list(known.values()))))
        refs = [known[r.lower()] for r in refs]
    chosen = None
    if args.get("nets"):
        try:
            chosen = [script_sch.need_net(nets, n) for n in args["nets"]]
        except script.Refused as exc:
            raise UserError(str(exc).capitalize() + ".")
    return refs, chosen


@action("electronics_info")
def electronics_info(ctx, args):
    doc = ctx.need_doc()
    if not args.get("design") and len(_elec().designs(doc)) > 1:
        return json_result({"designs": {o.Label: _summary(_elec().read(o)) for o in _elec().designs(doc)}},
                           "Several electronics designs: name one with design.")
    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    show = args.get("show")
    if not show:
        return json_result(dict({"name": obj.Label}, **_summary(design)))
    nets = netlist.build(design.schematic)
    refs, chosen = _wanted(design, nets, args)
    out = {}
    for one in show:
        out[one] = {
            "parts": _parts, "nets": _nets, "pins": _pins, "board": _board, "routing": _routing, "rules": _rules, "sheets": _sheets,
        }[one](design, nets, refs, chosen)
    return json_result(out)


def _cut(found, what):
    """Not more than a person or an AI can read at once."""
    if len(found) <= MOST:
        return found
    if isinstance(found, dict):
        short = dict(list(found.items())[:MOST])
        short["..."] = "%d more: narrow it down with %s" % (len(found) - MOST, what)
        return short
    return found[:MOST] + ["%d more: narrow it down with %s" % (len(found) - MOST, what)]


def _parts(design, nets, refs, chosen):
    where = {f.reference: f for f in design.board.footprints}
    out = {}
    for name, part in nets.parts.items():
        if refs and name not in refs:
            continue
        if chosen and not any((name == p[0]) for n in chosen for p in nets.nets[n]):
            continue
        use, symbol, _unit = part.placed[0]
        high = script_sch.paper_size(use.sheet)[1]
        one = {"value": part.value, "footprint": part.footprint.split(":")[-1], "on_sheet": [mm(symbol.x), mm(high - symbol.y)]}
        if use.box is not None:
            one["sheet"] = use.box.name
        if part.fields:
            one["fields"] = part.fields
        if not part.fitted:
            one["fitted"] = False
        fp = where.get(name)
        if fp is not None:
            one["on_board"] = script_board.told(design, fp.x, fp.y) + [fp.angle, fp.side]
        out[name] = one
    for name, fp in where.items():
        if name and name not in nets.parts and (not refs or name in refs) and not chosen:
            out[name] = {"footprint": fp.name, "on_board": script_board.told(design, fp.x, fp.y) + [fp.angle, fp.side], "only_on_the_board": True}
    return _cut(out, "refs")


def _nets(design, nets, refs, chosen):
    out = {}
    for name, pins in nets.nets.items():
        if chosen and name not in chosen or refs and not any(p[0] in refs for p in pins):
            continue
        if not chosen and not refs and len(pins) == 1 and script_sch.made_up(name):
            continue
        out[script_sch.shown(name)] = " ".join("%s.%s" % p[:2] for p in pins)
    return _cut(out, "nets or refs")


def _pins(design, nets, refs, chosen):
    if not refs:
        return "say of which parts, with refs"
    pads = {}
    for fp in design.board.footprints:
        if fp.reference in refs:
            for pad in fp.pads:
                if pad.number:
                    from ...ecad import place

                    pads[(fp.reference, pad.number)] = script_board.told(design, *place.pad_position(fp, pad))
    out = {}
    for name in refs:
        part = nets.parts.get(name)
        if part is None:
            continue
        rows = []
        for number, pin_name, kind in part.pins:
            for each in netlist.pin_numbers(number):
                net = nets.pads.get((name, each), "")
                row = {"pin": each, "name": pin_name, "kind": kind,
                       "net": "" if net.rsplit("/", 1)[-1].startswith("unconnected-(") else script_sch.shown(net)}
                if (name, each) in pads:
                    row["pad_at"] = pads[(name, each)]
                rows.append({k: v for k, v in row.items() if v not in ("", "~")})
        out[name] = rows
    return out


def _board(design, nets, refs, chosen):
    board = design.board
    return {
        "outline": script_board.size(design), "layers": list(board.copper), "thickness": mm(board.thickness),
        "cutouts": max(0, len([1 for _u, _p, closed in board_ops.edge_loops(board) if closed]) - 1),
        "pours": [{"net": script_sch.shown(z.net), "layers": z.layers, "filled": bool(z.fresh)} for z in board.zones if z.keepout is None],
        "keepouts": len([z for z in board.zones if z.keepout is not None]),
        "holes": {f.reference or f.name: script_board.told(design, f.x, f.y) for f in board.footprints if f.board_only},
        "outside_the_board": script_board.outside_board(design),
    }


def _routing(design, nets, refs, chosen):
    out = {}
    for t in design.board.tracks:
        if t.net and (not chosen or t.net in chosen):
            row = out.setdefault(script_sch.shown(t.net), {"tracks": [], "vias": []})
            row["tracks"].append([t.layer, mm(t.width)] + script_board.told(design, t.x1, t.y1) + script_board.told(design, t.x2, t.y2))
    for v in design.board.vias:
        if v.net and (not chosen or v.net in chosen):
            out.setdefault(script_sch.shown(v.net), {"tracks": [], "vias": []})["vias"].append(script_board.told(design, v.x, v.y) + [mm(v.size), mm(v.drill)])
    if not chosen:
        out = {net: {"tracks": len(row["tracks"]), "vias": len(row["vias"])} for net, row in out.items()}
    left = script_board.open_connections(design)
    return {"track": "[layer, width, x1, y1, x2, y2]", "via": "[x, y, diameter, drill]", "nets": out, "not_routed": left} if chosen else {
        "nets": out, "not_routed": left}


def _rules(design, nets, refs, chosen):
    rules = design.rules
    return {
        "smallest": {"clearance": mm(rules.clearance), "width": mm(rules.track), "edge": mm(rules.edge_clearance),
                     "annular": mm(rules.annular), "via": mm(rules.via), "drill": mm(rules.drill)},
        "net_classes": {c.name: {"clearance": mm(c.clearance), "width": mm(c.track), "via": mm(c.via), "drill": mm(c.via_drill),
                                 "nets": [script_sch.shown(n) for n, names in rules.assignments.items() if c.name in names]} for c in rules.classes},
    }


def _sheets(design, nets, refs, chosen):
    out = {}
    for use in nets.uses:
        wide, high = script_sch.paper_size(use.sheet)
        out[use.box.name if use.box is not None else "(the first)"] = {
            "paper": use.sheet.paper, "size": [mm(wide), mm(high)],
            "parts": [r for r, part in nets.parts.items() if any(u.path == use.path for u, _s, _n in part.placed)]}
    return out


# ------------------------------------------------------------------------------------------------------ the library
def _own(ctx, args):
    """The Design whose own library counts too, or None."""
    doc = ctx.doc
    found = _elec().designs(doc) if doc is not None else []
    if args.get("design") or len(found) == 1:
        return the_design(ctx, args.get("design"))
    return None


def _all_parts(ctx, args):
    own = _own(ctx, args)
    mine = list(_elec().read(own).library.parts) if own is not None else []
    return mine, parts.library().parts


@action("electronics_library")
def electronics_library(ctx, args):
    return {"search": _search, "show": _show, "make": _make, "families": _families}[args.get("action", "search")](ctx, args)


def _search(ctx, args):
    words, category = args.get("words", ""), args.get("category")
    if category and category not in parts.categories():
        raise UserError("There is no category %r: %s." % (category, ", ".join(parts.categories())))
    if not words and not category:
        library = parts.library()
        count = {c: sum(1 for p in library.parts if p.category == c) for c in parts.categories()}
        return json_result({"categories": count, "parts": len(library.parts)}, "Search with words, or one category.")
    found = parts.find(words, category)
    names = {p.name for p in found}
    mine = [p for p in _all_parts(ctx, args)[0] if p.name not in names and all(
        w in " ".join([p.name, p.value, p.description, p.category]).lower() for w in words.lower().split())]
    further = _further(words) if not category else []
    if not found and not mine and not further:
        return bridge_core.result(
            "No part fits all of %r. Try fewer words, or make one: electronics_library action make, with the sizes and pins of its data "
            "sheet (families lists the packages)." % words)
    rows = [dict({"part": p.name, "is": p.description, "footprint": p.footprint.split(":")[-1]}, **({"of_this_design": True} if p in mine else {}))
            for p in mine] + [row for row in further if row["from"] == "My Library"] + [
        {"part": p.name, "is": p.description, "footprint": p.footprint.split(":")[-1]} for p in found] + [row for row in further if row["from"] != "My Library"]
    text = "%d parts%s:" % (len(rows), ", the 40 closest" if len(rows) > 40 else "")
    return json_result([{k: v for k, v in row.items() if v} for row in rows[:40]], text)


def _further(words):
    """Parts of My Library and of the other libraries on this computer: place them by the name that is given here."""
    from ... import electronics_my_library as mine

    if not mine.ready():
        mine.refresh()
    return [{"part": row.id, "is": row.description, "footprint": row.footprint.split(":")[-1], "from": row.place.title, "license": row.license or "not stated"}
            for row in mine.SHELVES.search(words, 40)]


def _lent(name):
    from ... import electronics_my_library as mine

    try:
        row = mine.SHELVES.find(name)
        return mine.SHELVES.fetch(row) if row is not None else None
    except ValueError as exc:
        raise UserError("Not done: %s" % exc)


def _show(ctx, args):
    name = args["part"]
    mine, theirs = _all_parts(ctx, args)
    for same in (lambda p: p.name == name, lambda p: p.name.lower() == name.lower()):
        part = next((p for p in list(mine) + list(theirs) if same(p)), None)
        if part is not None:
            break
    lent = _lent(name) if part is None else None
    if lent is not None:
        part = lent.thing
    if part is None:
        near = [p.name for p in parts.find(name)][:8]
        raise UserError("There is no part %r%s." % (name, "; there is " + ", ".join(near) if near else ": search finds the names"))
    own = _own(ctx, args)
    shelves = ([_elec().read(own).library] if own is not None else []) + [parts.library()]
    if lent is not None:
        shelves = [lent.library]
    symbol, library = sch_ops.find_symbol(shelves, part.symbol)
    footprint = sch_ops.find_footprint(shelves, part.footprint) if part.footprint else None
    out = {"part": part.name, "is": part.description, "value": part.value, "category": part.category}
    if symbol is not None:
        flat = sch_ops.flat(symbol, library)
        out["pins"] = [{k: v for k, v in {"pin": p.number, "name": "" if p.name == "~" else p.name, "kind": p.kind,
                                           "unit": p.unit if flat.units > 1 else 0}.items() if v} for p in flat.pins]
        if flat.units > 1:
            out["units"] = flat.units
    if footprint is not None:
        out["footprint"] = _footprint_told(footprint)
    else:
        out["footprint"] = "none: it cannot go on a board"
    out.update({k: v for k, v in {"fields": part.fields, "datasheet": part.datasheet, "source": part.source}.items() if v})
    return json_result({k: v for k, v in out.items() if v})


def _footprint_told(footprint):
    from ...ecad import auto_place

    x1, y1, x2, y2 = auto_place.courtyard(footprint)
    pads = [{"pad": p.number, "at": [mm(p.x), mm(-p.y) + 0], "size": [mm(p.width), mm(p.height)], **({"drill": mm(p.drill)} if p.drill else {})}
            for p in footprint.pads]
    return {"name": footprint.name, "needs_room": [mm(x2 - x1), mm(y2 - y1)], "pads": pads[:80], **({"more_pads": len(pads) - 80} if len(pads) > 80 else {})}


def _families(ctx, args):
    from ...ecad.parts import packages

    words = args.get("words", "").lower().split()
    out = {}
    for name, family in packages.FAMILIES.items():
        if not all(w in " ".join([name, family.title, family.category] + list(family.presets)).lower() for w in words):
            continue
        if words:
            sizes = {}
            for one in family.fields:
                text = one.label + (" (mm)" if one.unit == "mm" else "")
                text += ": one of %s" % ", ".join(str(c) for c in one.choices) if one.choices else ", %g to %g" % (one.low, one.high) if one.low is not None else ""
                sizes[one.key] = "%s, else %s" % (text, one.default)
            out[name] = {"is": family.title, "sizes": sizes, "ready_made": list(family.presets)[:20]}
        else:
            out[name] = "%s (%d ready-made)" % (family.title, len(family.presets))
    if not out:
        raise UserError("No package family fits %r. Without words all of them are listed." % args.get("words"))
    return json_result(out, None if words else "The families; with words (a family's name) also the sizes each takes.")


def _make(ctx, args):
    from ...ecad import auto_symbol
    from ...ecad.parts import packages

    obj = the_design(ctx, args.get("design"))
    electronics, name = _elec(), args["name"].strip()
    shelves = [electronics.read(obj).library, parts.library()]
    if any(p.name.lower() == name.lower() for shelf in shelves for p in shelf.parts):
        raise UserError("There is a part %r already: give this one another name." % name)
    notes = []
    footprint = None
    if "package" in args:
        family = packages.FAMILIES.get(args["package"]["family"])
        if family is None:
            raise UserError("There is no package family %r%s." % (args["package"]["family"], script.near(args["package"]["family"], packages.FAMILIES)))
        try:
            footprint = family.make(args["package"].get("sizes"), "")
        except (ValueError, TypeError) as exc:
            raise UserError("Not done: %s. electronics_library families, words %r, lists the sizes." % (str(exc).rstrip("."), family.name))
        footprint.library = "Design"
    elif "footprint" in args:
        footprint = sch_ops.find_footprint(shelves, args["footprint"])
        if footprint is None:
            raise UserError("There is no footprint %r%s." % (args["footprint"], script.near(args["footprint"], [f.name for s in shelves for f in s.footprints])))
    symbol, fresh = None, False
    if "pins" in args:
        try:
            symbol, fresh = auto_symbol.box(name, args["pins"], args.get("prefix", "U"), "Design"), True
        except ValueError as exc:
            raise UserError("Not done: %s" % exc)
    else:
        symbol, _library = sch_ops.find_symbol(shelves, args["symbol"])
        if symbol is None:
            raise UserError("There is no symbol %r%s." % (args["symbol"], script.near(args["symbol"], [s.name for shelf in shelves for s in shelf.symbols])))
    if footprint is not None:
        pads = {p.number for p in footprint.pads if p.number}
        pins = {n for p in symbol.pins for n in netlist.pin_numbers(p.number)}
        if pins - pads:
            raise UserError("Not done: the footprint %s has no pad for pin %s (its pads: %s)." % (
                footprint.name, ", ".join(sorted(pins - pads, key=board_ops.natural)), ", ".join(sorted(pads, key=board_ops.natural))))
        if pads - pins:
            notes.append("Pads without a pin: %s." % ", ".join(sorted(pads - pins, key=board_ops.natural)))
    else:
        notes.append("It has no footprint: it can stand in the schematic, not on the board.")
    if not args.get("source"):
        notes.append("Where its sizes are from is not stated: compare them with the data sheet before a board is ordered.")
    part = m.Part(name=name, description=args.get("description", ""), category="Own parts", symbol=symbol.id,
                  footprint=footprint.id if footprint is not None else "", value=args.get("value", name), source=args.get("source", ""))

    def work():
        with electronics.edit(obj, ctx.title, ["library"]) as design:
            library = design.library
            if fresh:
                library.symbols.append(symbol)
            if footprint is not None and sch_ops.find_footprint([library], footprint.id) is None:
                library.footprints.append(footprint.copy())
            library.parts.append(part)

    ctx.change(work)
    out = {"part": name, "pins": len(symbol.pins), "notes": notes}
    if footprint is not None:
        out["footprint"] = _footprint_told(footprint)
    return json_result({k: v for k, v in out.items() if v}, "%s is in the library of %s: place it by this name." % (name, obj.Label))


# --------------------------------------------------------------------------------------------- schematic and board
@action("electronics_schematic")
def electronics_schematic(ctx, args):
    obj, report = _script(ctx, script_sch, args)
    return json_result(report, "%s: the schematic is changed (one undo step)." % obj.Label)


@action("electronics_board")
def electronics_board(ctx, args):
    obj, report = _script(ctx, script_board, args)
    return json_result(report, "%s: the board is changed (one undo step)." % obj.Label)


# ------------------------------------------------------------------------------------------------------- the checks
@action("electronics_check")
def electronics_check(ctx, args):
    from ...ecad import advice, finding

    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    which, only = args.get("which", "all"), args.get("rules")
    out, notes, found = {}, [], []
    known = set()
    for kind, module in (("erc", script_board.engine("erc")), ("drc", script_board.engine("drc"))):
        if module is None:
            continue
        known |= set(module.SEVERITIES)
        if which not in ("all", kind):
            continue
        if kind == "drc" and not design.board.footprints and which == "all":
            notes.append("The board is empty: only the schematic was checked.")
            continue
        some = [rule for rule in only or () if rule in module.SEVERITIES]
        if only and not some:
            continue
        got = module.check(design) if kind == "erc" else module.check(design, some or None)
        made = [f for f in got if not some or f.rule in some]
        found += [(kind, f) for f in made]
        out[kind] = {"errors": sum(f.severity == "error" for f in made), "warnings": sum(f.severity != "error" for f in made)}
        if getattr(got, "accepted", None):
            out[kind]["accepted_before"] = len(got.accepted)
        notes += getattr(got, "notes", [])
    wrong = [rule for rule in only or () if rule not in known]
    if wrong:
        raise UserError("There is no rule %s%s." % (wrong[0], script.near(wrong[0], sorted(known))))
    found.sort(key=lambda one: finding.LEVELS.index(one[1].severity))
    most = args.get("limit", 40)
    out["findings"] = [_finding(design, kind, one) for kind, one in found[:most]]
    if len(found) > most:
        out["more"] = len(found) - most
    helps = {one.rule: advice.words(one.rule) for _kind, one in found[:most]}
    out["what_helps"] = {rule: text for rule, text in helps.items() if text}
    if notes:
        out["notes"] = notes
    out = {k: v for k, v in out.items() if v}
    errors = sum(one[1].severity == "error" for one in found)
    if not found:
        text = "Nothing to complain about."
    else:
        text = "%d error%s, %d warning%s." % (errors, "s"[errors == 1:], len(found) - errors, "s"[len(found) - errors == 1:])
    return json_result(out, text)


@action("electronics_simulate")
def electronics_simulate(ctx, args):
    from ...ecad import sim_setup, spice, spice_design, spice_swing, spice_told, spice_verdict

    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    found = netlist.build(design.schematic)
    if not found.parts:
        raise UserError("The schematic is empty: electronics_schematic draws the circuit.")
    try:
        kept = sim_setup.of(design)  # (the sources and the 0 V the person set in the window count here too)
        supplies = {net.strip("/"): sim_setup.source_words(source) for net, source in kept["supplies"].items()
                    if any(one.strip("/").lower() == net.strip("/").lower() for one in found.nets)}  # fmt: skip
        for net, words in (args.get("supplies") or {}).items():
            supplies = {one: value for one, value in supplies.items() if one.lower() != net.strip("/").lower()}
            supplies[net] = words
        ground = kept["ground"] or None
        # (first the supplies alone: "dc +5V ..." means the source of that net)
        plain = spice_design.deck(design, supplies, ground)
        found = [] if args.get("analysis") else spice_swing.swings(plain)
        seconds = spice_swing.length(found) if found else 0
        analysis = "tran %g %g" % (seconds / 200, seconds) if found else spice_told.named(plain, args.get("analysis") or "op")
        deck, result = spice_design.simulate(design, analysis, supplies, ground, switched=args.get("switches"))
        judged = spice_verdict.verdict(design, deck, result)
        out = spice_told.tell(spice_told.with_supplies(deck, result), args.get("curves"), args.get("points", 40))
    except spice.Problem as exc:
        raise UserError(str(exc))
    kind = analysis.split()[0].lower()
    if kind != "op":
        out = {"over": {"time": "time, s", "frequency": "frequency, Hz"}.get(result.axis, spice_told.supply_of(deck, result.axis) + ", V"), **out}
    out = {**judged.told(), **out}
    if deck.switches:
        out["switches"] = deck.switches
    out["supplies"] = {net.strip("/"): words for net, words in deck.supplies.items()}
    notes = list(dict.fromkeys(n for n in list(result.notes) + list(deck.notes) if " takes no part: " not in n))
    if notes:
        out["notes"] = notes[:20]
    text = {"op": "At rest, in V and A.", "tran": "Over time.", "dc": "A supply swept.", "ac": "Small signals over frequency."}[kind]
    return json_result(out, "%s %s" % (text, judged.head))


def _finding(design, kind, one):
    row = {"check": kind, "rule": one.rule, "is": one.severity, "text": one.text}
    if one.place is not None:
        if kind == "drc":
            row["at"] = script_board.told(design, *one.place)
        else:
            use = next((u for u in netlist.uses(design.schematic) if u.path == one.sheet), None)
            sheet = use.sheet if use is not None else design.schematic.sheets[design.schematic.root]
            row["at"] = [mm(one.place[0]), mm(script_sch.paper_size(sheet)[1] - one.place[1])]
            if use is not None and use.box is not None:
                row["sheet"] = use.box.name
    if one.layer:
        row["layer"] = one.layer
    return row


# ------------------------------------------------------------------------------------------------- picture and 3D
_APP = []


def _can_paint():
    """Texts need Qt's fonts, and those a running Qt: without a window (headless) one is started that shows nothing."""
    from ...compat import QtCore, QtGui

    there = QtCore.QCoreApplication.instance()
    if there is None:
        if sys.platform.startswith("linux"):
            os.environ["QT_QPA_PLATFORM"] = "offscreen"
        _APP.append(QtGui.QGuiApplication(["fission180"]))
    elif not isinstance(there, QtGui.QGuiApplication):
        raise UserError("No picture can be made here: Qt runs without its fonts.")


@action("electronics_picture")
def electronics_picture(ctx, args):
    import base64

    from ... import electronics_draw, electronics_pcb_draw, electronics_sch_draw
    from ...compat import QtCore

    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    view, wide = args.get("view", "board"), args.get("width", 1200)
    path = ctx.full_path(args["path"]) if "path" in args else None
    if path:
        if not path.lower().endswith(".png"):
            path += ".png"
        _check_overwrite(ctx, path)
        if not os.path.isdir(os.path.dirname(path)):
            raise UserError("There is no folder %s." % os.path.dirname(path))
    _can_paint()
    nets = netlist.build(design.schematic)
    refs, chosen = _wanted(design, nets, args)
    if view == "schematic":
        if "layers" in args:
            raise UserError("layers goes with view board.")
        file = _sheet_file(nets, args.get("sheet"))
        scene = electronics_sch_draw.sheet_scene(design, file)
        uids = [symbol.uid for name in refs or () for use, symbol, _unit in nets.parts[name].placed if use.file == file] if refs else []
        if refs and not uids:
            raise UserError("%s is not on that sheet." % ", ".join(refs))
        box = scene.box(uids or [key for key in scene.keys]) or scene.bounds()
        marked = _of_nets(nets, file, chosen, design) if chosen else ()
        image = electronics_draw.render(scene, wide, _height(wide, box), _wider(box), chosen=marked)
    else:
        if "sheet" in args:
            raise UserError("sheet goes with view schematic.")
        board = design.board
        for layer in args.get("layers") or ():
            try:
                board_ops.need_layer(board, layer)
            except board_ops.BoardError as exc:
                raise UserError(str(exc))
        if not board.footprints and not board.graphics and not board.tracks:
            raise UserError("The board is empty: place parts in the schematic first (electronics_schematic).")
        by_name = {fp.reference: fp for fp in board.footprints}
        missing = [r for r in refs or () if r not in by_name]
        if missing:
            raise UserError("%s is not on the board." % ", ".join(missing))
        box = _around([board_ops.footprint_box(by_name[r]) for r in refs]) if refs else board_ops.bounds(design)
        below = bool(args.get("layers")) and all(one.startswith("B.") for one in args["layers"])
        if chosen:
            design = _only_nets(design, chosen)
        image = electronics_pcb_draw.render(design, wide, _height(wide, box), args.get("layers"), below, _wider(box))
    buffer = QtCore.QBuffer()
    buffer.open(QtCore.QIODevice.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise UserError("The picture could not be made.")
    data = bytes(buffer.data())
    if path:
        with open(path, "wb") as handle:
            handle.write(data)
    text = "The %s of %s, %d x %d%s." % (view, obj.Label, image.width(), image.height(), ": " + path if path else "")
    if view == "board" and below:
        text += " Seen from below."
    return bridge_core.result(text, image_png_base64=base64.b64encode(data).decode("ascii"))


def _sheet_file(nets, name):
    for use in nets.uses:
        if name is None or (use.box is not None and use.box.name.lower() == name.lower()) or use.file == name:
            return use.file
    raise UserError("There is no sheet %s%s." % (name, script.near(name, [u.box.name for u in nets.uses if u.box is not None])))


def _around(boxes):
    boxes = [b for b in boxes if b is not None]
    if not boxes:
        return None
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _wider(box, by=3_000_000):
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def _height(wide, box):
    """The picture as high as what is on it needs."""
    share = (box[3] - box[1] + 6e6) / max(1.0, box[2] - box[0] + 6e6) if box else 0.7
    return int(max(wide * 0.3, min(wide * 1.4, wide * share)))


def _of_nets(nets, file, chosen, design):
    """The uids on the sheet of the parts whose pins are on these nets."""
    names = {p[0] for net in chosen for p in nets.nets[net]}
    return [symbol.uid for name in names for use, symbol, _unit in nets.parts[name].placed if use.file == file]


def _only_nets(design, chosen):
    """A copy whose copper is that of these nets (the parts stay)."""
    from dataclasses import replace

    board = replace(design.board)
    board.tracks = [t for t in design.board.tracks if t.net in chosen]
    board.vias = [v for v in design.board.vias if v.net in chosen]
    board.zones = [z for z in design.board.zones if z.net in chosen]
    return replace(design, board=board)


@action("electronics_to_design")
def electronics_to_design(ctx, args):
    from ... import electronics_board3d, electronics_sketch
    from .sketch_actions import _sketch

    obj = the_design(ctx, args.get("design"))
    elec, how, done = _elec(), args.get("outline"), ""
    zero = list(elec.read(obj).link.origin)
    case, about = None, []
    if how == "own" and electronics_sketch.linked(obj) is None:
        raise UserError("The outline follows no sketch: it is the board's own already.")
    sketch = _sketch(ctx, how) if how and how != "own" else None

    def all_of_it():
        """One undo step: when the box cannot be made, the outline is as it was too."""
        nonlocal case
        if how == "own":
            electronics_sketch.unlink(obj)
        elif how:
            (electronics_sketch.link if args.get("follow", True) else electronics_sketch.copy)(obj, sketch)
        if script_board.size(elec.read(obj)) == "no outline yet":
            raise UserError("The board has no outline yet: electronics_board outline (or arrange) draws one, or outline here names a sketch.")
        if "show" in args:
            with elec.edit(obj, ctx.title, ["design"]) as design:
                electronics_board3d.shows(design, args["show"])
        report = electronics_board3d.update(obj)
        if args.get("enclosure") is not None:
            case = _enclosure(obj, args["enclosure"], about)
        return report

    try:
        report = ctx.change(all_of_it)
    except elec.ElectronicsError as exc:
        raise UserError("Not done: %s" % exc)
    if how == "own":
        done = " The outline is the board's own again."
    elif how:
        done = " Its outline %s the sketch %s." % ("follows" if args.get("follow", True) else "was taken from", sketch.Label)
    design = elec.read(obj)
    board = electronics_board3d.component(obj)
    out = {"component": board.Name, "label": board.Label, "parts": len(electronics_board3d.parts_in(board)), "for_a_case": _for_a_case(design, board)}
    notes = list(report.words or []) + about
    if list(design.link.origin) != zero and design.board.footprints:
        notes.append("The board's zero is now %s: places of electronics_board count from there." % (
            "the sketch's own" if done else "its lower left corner"))
    if case is not None:
        out["enclosure"] = case
        done += " The box round it follows it too."
    if notes:
        out["notes"] = notes
    return json_result(out, "The board is in the 3D design%s, and follows every change from now on.%s" % ("" if report or done else " already", done))


def _enclosure(obj, wanted, notes):
    """The box and the lid round the board: made, or the one that is there changed. Inside the call's undo step."""
    from ... import electronics_enclosure as case
    from ... import parameters
    from ...extrude import ExtrudeError

    near = {name: uid for uid, name, _wants in case.openings(obj)}
    chosen = {}
    for name, on in (wanted.get("openings") or {}).items():
        if name not in near:
            raise UserError("%s is not at the board's edge, so it gets no cut-out. At the edge: %s." % (name, ", ".join(sorted(near)) or "nothing"))
        chosen[near[name]] = bool(on)
    names = {"gap": "Opening"}
    values = {names.get(key, key.capitalize()): float(value) for key, value in wanted.items() if key != "openings"}
    part = next(iter(case.enclosures(obj)), None)
    try:
        if part is None:
            part = case.make(obj, values, chosen)
        else:
            for name, value in values.items():
                parameters.set_user(obj.Document, "%s_%s" % (case._load(part)["prefix"], name), "%.6g mm" % value)
            case.choose(part, chosen)
    except (_elec().ElectronicsError, ExtrudeError) as exc:
        raise UserError("No enclosure: %s" % exc)
    notes += case.words(part)
    data = case._load(part)
    return {"component": part.Name, "label": part.Label, "bodies": [data["base"], data["lid"]], "parameters": data["prefix"] + "_...",
            "openings": sorted(name for name, uid in near.items() if "opening " + uid in data["steps"]
                               and not getattr(obj.Document.getObject(data["steps"]["opening " + uid][1]), "Suppressed", False))}  # fmt: skip


def _for_a_case(design, board):
    """What a case has to leave room for, in the design's own coordinates (mm)."""
    import Part

    from ... import electronics_board3d as b3d
    from ...ecad import place

    def box_of(thing):
        shape = Part.getShape(thing, transform=False)
        if shape.isNull():
            return None
        shape = shape.copy()
        shape.Placement = thing.getGlobalPlacement().multiply(shape.Placement)
        box = shape.BoundBox
        return [round(v, 2) for v in (box.XMin, box.YMin, box.ZMin, box.XMax, box.YMax, box.ZMax)]

    out = {"boxes": "[x1, y1, z1, x2, y2, z2] mm", "all": box_of(board), "board_thickness": round(b3d.top_of(design), 3)}
    by_uid = b3d.parts_in(board)
    out["connectors"] = {fp.reference: box_of(by_uid[fp.uid]) for fp in design.board.footprints
                         if fp.uid in by_uid and auto_place.CONNECTOR.match(fp.reference or "")}  # fmt: skip
    out["screw_holes"] = []
    for fp in design.board.footprints:
        for pad in fp.pads:
            if pad.drill >= 2_000_000 and (fp.board_only or len(fp.pads) == 1):
                at = board.getGlobalPlacement().multVec(b3d.spot(design, *place.pad_position(fp, pad), b3d.top_of(design)))
                out["screw_holes"].append({"at": [round(v, 3) for v in at], "diameter": mm(pad.drill)})
    return {key: value for key, value in out.items() if value}


# -------------------------------------------------------------------------------------------------------- the files
@action("electronics_export")
def electronics_export(ctx, args):
    from ...ecad import fab, fab_view

    obj = the_design(ctx, args.get("design"))
    design = _elec().read(obj)
    folder = ctx.full_path(args["folder"])
    if os.path.exists(folder) and not os.path.isdir(folder):
        raise UserError("%s is a file, not a folder." % folder)
    what = args.get("what") or ["gerber", "bom", "positions", "drawing"]
    out = {"folder": folder, "files": []}
    makers = [k for k in what if k != "kicad"]
    house = "" if args.get("maker") in (None, "any") else args["maker"]
    try:
        if makers:
            order = fab_view.Order(design, obj.Label)
            made, report = order.files(house, makers + (["drill"] if "gerber" in makers else []))
            if "drawing" in makers:
                from ...electronics_fab_drawing import drawing_pdf

                pdf = drawing_pdf(order.sheets(house), order.name)
                if pdf:
                    made["%s-drawing.pdf" % fab.gerber.safe_name(order.name)] = pdf
            zips = ["%s-gerbers.zip" % fab.gerber.safe_name(order.name)] if args.get("zip") else []
            _check_overwrite(ctx, [os.path.join(folder, name) for name in list(made) + zips])
            order.look_over(seconds=60)
            report.problems, report.notes = order.problems, order.notes + [n for n in report.notes if n not in order.notes]
            if "drawing" in makers and not pdf:
                report.notes.append("No drawing: it needs a closed outline of the board.")
            fab.save(made, report, folder, order.name, upload=bool(args.get("zip")))
            out["files"] += report.files
            for key in ("problems", "notes"):
                if getattr(report, key):
                    out[key] = getattr(report, key)
            out["order_form"] = {k: v for k, v in report.summary}
        if "kicad" in what:
            from ...ecad.kicad import project

            name = project.safe_name(design.schematic.project or obj.Label)
            there = project.save_project(design, folder, name, look=True).files  # (what would really be replaced)
            _check_overwrite(ctx, [os.path.join(folder, one) for one in there])
            report = project.save_project(design, folder, name)
            out["files"] += report.files
            if report.notes:
                out["notes"] = list(out.get("notes") or []) + report.notes
    except OSError as exc:
        raise UserError("The files could not be written into %s: %s" % (folder, exc))
    except ValueError as exc:
        raise UserError("Not done: %s" % exc)
    log("AI: %d electronics files" % len(out["files"]))
    bad = out.get("problems")
    return json_result(out, "The files are written%s." % (", but this board cannot be made like this yet (problems)" if bad else ""))

