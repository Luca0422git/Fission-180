#!/usr/bin/env python3
"""Reads KiCad schematics and symbol libraries with our own reader, writes them again, and proves that nothing was lost.

    python3 tools/fission180/ecad/kicad_files.py <folder or root .kicad_sch or .kicad_sym> ...
        --no-kicad    only our own two checks (fast)
        --quick       without KiCad's ERC

For every project (a .kicad_pro with a .kicad_sch) and library:
1. read(write(read(x))) == read(x)
2. every node of the original is in what we wrote (a comparison of the files' trees that knows the older notations and
   leaves out what stands at KiCad's default)
3. KiCad opens it; its netlist and its ERC report say the same for the original and for ours."""

import argparse
import collections
import re
import shutil
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src/Mod/Fission180"), str(Path(__file__).parent)]

import kicad_run  # noqa: E402

from fission180.ecad.kicad import pieces, sch, sexpr, sym  # noqa: E402
from fission180.ecad.units import mm_text  # noqa: E402

# ------------------------------------------------------------------------------------------- comparing two trees
# at KiCad's default: the older or newer notation leaves them out
DEFAULTS = {
    ("embedded_fonts", "no"), ("in_pos_files", "yes"), ("duplicate_pin_numbers_are_jumpers", "no"), ("show_name", "no"),
    ("do_not_autoplace", "no"), ("exclude_from_sim", "no"), ("in_bom", "yes"), ("on_board", "yes"), ("dnp", "no"),
    ("hide", "no"), ("bold", "no"), ("italic", "no"), ("color", "0", "0", "0", "0"), ("body_style", "1"), ("convert", "1"),
    ("offset", "0.508"), ("scale", "1"), ("type", "default"), ("body_styles", "demorgan"), ("fields_autoplaced", "no"),
    ("type", "none"),
}  # fmt: skip
WRITER = {"version", "generator", "generator_version", "id"}  # who wrote it; KiCad 6's numbers of the fields
FLAGS = {"hide", "bold", "italic", "fields_autoplaced", "power", "do_not_autoplace", "show_name"}
NAMED = {"property", "project", "path", "pin", "symbol", "label", "global_label", "hierarchical_label", "bus_alias", "sheet",
         "table_cell", "comment", "alternate"}  # fmt: skip
RENAMED = {"Sheet name": "Sheetname", "Sheet file": "Sheetfile", "ki_description": "Description"}
NUMBER = re.compile(r"-?\d+(\.\d+)?([eE]-?\d+)?\Z")


def _atom(value, plain=False):
    if not plain and NUMBER.match(value):
        return ("%.6f" % float(value)).rstrip("0").rstrip(".").replace("-0", "0") if float(value) == 0 else "%.6g" % float(value)
    return str(value)


def flat(node, path=(), out=None, own=("", ())):
    """The tree as {(names from the root, values): how often}. `own`: (project, its sheets' paths): we file the references
    of these sheets under the project's name, whatever name (or none) the file has there."""
    out = collections.Counter() if out is None else out
    tag = node[0]
    values, children = [], []
    for one in node[1:]:
        if isinstance(one, list):
            children.append(one)
        elif one in FLAGS and not isinstance(one, sexpr.Quoted) and tag != "pin_type":
            children.append([one, "yes"])
        else:
            values.append(_atom(one, isinstance(one, sexpr.Quoted)))
    if tag == "property":
        values = [RENAMED.get(values[0], values[0])] + values[1:]
        hidden = [c for c in children if c[0] == "hide"]
        effects = next((c for c in children if c[0] == "effects"), None)
        if hidden and effects is not None:
            children = [c for c in children if c[0] != "hide"]
            children = [c + hidden if c is effects else c for c in children]
    if tag == "property" and not any(c[0] == "effects" for c in children):  # (KiCad 6: the usual size is not said)
        children.append(["effects", ["font", ["size", "1.27", "1.27"]]])
    if tag == "color" and len(values) == 4:
        values[3] = "%.3f" % (round(float(values[3]) * 255) / 255) if float(values[3]) else "0"
    if tag == "project" and any(len(c) > 1 and str(c[1]) in own[1] for c in children):
        values = [own[0]]
    if tag == "name" and values == ["~"]:  # (KiCad 9's name of a pin that has none)
        values = [""]
    if tag == "data":
        values = ["".join(node[1:]).replace(" ", "")]
    if tag in ("power", "hide") and not values:
        values = ["global" if tag == "power" else "yes"]
    if tag == "power" and values == ["yes"]:
        values = ["global"]
    if tag in FLAGS and not values:
        values = ["yes"]
    if tag == "arc" and any(c[0] == "radius" for c in children):  # KiCad 5's arcs: we write the middle in its place
        children = [c for c in children if c[0] != "radius"] + [_middle(node)]
    if tag in WRITER or (tag, *values) in DEFAULTS:
        return out
    uid = next((str(c[1]) for c in children if c[0] == "uuid" and len(c) > 1), "")
    here = path + ((tag, uid or (values[0] if tag in NAMED and values else "")),)
    if values or not children:
        if not (tag in ("fill", "stroke", "font", "effects", "pin_names", "pin_numbers") and not children):
            out[(here, " ".join(values))] += 1
    for one in children:
        if one:
            flat(one, here, out, own)
    return out


def _middle(arc):
    x, y = pieces.read_graphic(arc).points[1]
    return ["mid", mm_text(x), mm_text(y)]


def missing(before, after, own=("", ())):
    """[text] of what is in the tree `before` and not in `after` (and the other way round: "added")."""
    a, b = flat(before, own=own), flat(after, own=own)

    def show(key):
        path, values = key
        return "/".join(tag + ("[%s]" % name if name else "") for tag, name in path[1:]) + " = " + values

    return ["lost: " + show(k) for k in (a - b)] + ["added: " + show(k) for k in (b - a)]


KICAD_8 = 20231120  # the format of its schematics


def modern(trees, schematic):
    """Brings KiCad 6's trees {file: tree} into the later order: the references and pages that stood in the root's file go
    to the symbols and sheets they are of. Gives back how many were of nothing that is there."""
    root = trees[schematic.root]
    pages = sexpr.child(root, "sheet_instances")
    references = sexpr.child(root, "symbol_instances")
    if references is None:
        return 0
    root.remove(references)
    start, own = "/" + schematic.top.uid, {}
    for where, file, _name in sch.paths(schematic):
        for node in sexpr.children(trees[file]):
            if node[0] in ("symbol", "sheet"):
                own["%s/%s" % (where, sexpr.value(node, "uuid"))] = (where, node)
    nowhere = 0
    for given in references[1:] + pages[1:]:
        path = given[1] if given[1].startswith(start) else start + given[1].rstrip("/")
        if path == start:
            continue
        if path not in own:
            nowhere += 1
            continue
        where, node = own[path]
        if sexpr.child(node, "instances") is None:
            node.append(["instances", ["project", sexpr.Quoted(schematic.project)]])
        known = [part for part in given[2:] if part[0] not in ("value", "footprint")]  # (they are the symbol's fields)
        sexpr.child(node, "instances")[1].append(["path", sexpr.Quoted(where)] + known)
    pages[1:] = [given for given in pages[1:] if given[1] == "/"]
    return nowhere


# ---------------------------------------------------------------------------------------------- the three checks
class Folder:
    """The files of a folder, read when they are asked for."""

    def __init__(self, folder):
        self.folder, self.read = Path(folder), {}

    def get(self, name, default=None):
        path = self.folder / name
        if name not in self.read and path.is_file():
            self.read[name] = path.read_text("utf-8")
        return self.read.get(name, default)


def check_schematic(path, with_kicad=True, with_erc=True):
    """{"sheets", "lost" [text], "same" (read twice), "netlist", "erc": "" or what differs}"""
    path = Path(path)
    files, notes = Folder(path.parent), []
    first = sch.read(files, path.name, notes=notes)
    texts = sch.write(first)
    second = sch.read(texts, path.name)
    wanted = first.copy()
    for sheet in wanted.sheets.values():
        sheet.version = max(sheet.version, pieces.KICAD_9)
    answer = {"sheets": len(texts), "notes": notes, "same": second == wanted, "lost": [], "netlist": "", "erc": ""}
    own = first.project, {place for place, _file, _name in sch.paths(first)}
    trees = {name: sexpr.parse(files.get(name)) for name in texts}
    for note in notes:  # a power symbol of an old file has its net's name now: said to the person, so not lost
        named = re.match(r'Power symbols "(.*)" are named (.*) now', note)
        for tree in trees.values() if named else ():
            for node in sexpr.children(tree, "symbol"):
                for field in sexpr.children(node, "property"):
                    if field[1:3] == ["Value", named[1]] and str(sexpr.value(node, "lib_id")).startswith("power:"):
                        field[2] = sexpr.Quoted(named[2])
    nowhere = modern(trees, first)
    if nowhere:
        notes.append("%d references in the file are of parts that are not there" % nowhere)
    for name, text in texts.items():
        answer["lost"] += ["%s: %s" % (name, one) for one in missing(trees[name], sexpr.parse(text), own)]
    if with_kicad:
        newest = max(sheet.version for sheet in first.sheets.values())
        version = 10 if newest > pieces.KICAD_9 else 9
        with tempfile.TemporaryDirectory(prefix="fission180-files-") as folder:
            goal = Path(folder) / "p"
            shutil.copytree(path.parent, goal, ignore=shutil.ignore_patterns("*.kicad_pcb", "*.step", "*.wrl", "*.pdf"))
            for name, text in texts.items():
                (goal / name).write_text(text, "utf-8")
            before_8 = min(sheet.version for sheet in first.sheets.values()) < KICAD_8
            answer["netlist"] = _same(path, goal / path.name, lambda p: _netlist(p, version, before_8))
            if with_erc:
                answer["erc"] = _same(path, goal / path.name, lambda p: _erc(p, version))
                if answer["erc"]:  # does it come from the order of the items alone? then nothing is lost
                    for name, text in texts.items():
                        (goal / name).write_text(ordered_as(files.get(name), text), "utf-8")
                    if not _same(path, goal / path.name, lambda p: _erc(p, version)):
                        notes.append("ERC is the same only with the items in the original's order: " + answer["erc"][:90])
                        answer["erc"] = ""
    return answer


def ordered_as(original, text):
    """`text` with its items in the order they have in `original`: KiCad's ERC reports only the first of two findings that it
    takes for the same, so what it says depends on the order (KiCad 7 and older have another one than KiCad 9)."""
    ids = [sexpr.value(node, "uuid") for node in sexpr.children(sexpr.parse(original))]
    place = {uid: n for n, uid in enumerate(ids) if uid}
    tree = sexpr.parse(text)
    known = [node for node in tree[1:] if isinstance(node, list) and node[0] != "uuid" and sexpr.value(node, "uuid") in place]
    moved = {id(node) for node in known}
    rest = [node for node in tree if id(node) not in moved]
    return sexpr.write(rest + sorted(known, key=lambda node: place[sexpr.value(node, "uuid")]))


def _one_description(part):
    """A part whose descriptions stand in one place. Up to KiCad 7 "Description" is a field like any other, since KiCad 8
    it is the part's own: the same words are then told in another place."""
    texts = set()

    def rest(node):
        out = []
        for one in node:
            if isinstance(one, list):
                named = next((str(x[1]).lower() for x in one if isinstance(x, list) and x[:1] == ["name"] and len(x) > 1), "")
                if one[:1] == ["description"] or one[:1] in (["field"], ["property"]) and named == "description":
                    value = next((x[1] for x in one if isinstance(x, list) and x[:1] == ["value"]), one[-1])
                    texts.add(value if isinstance(value, str) else "")
                    continue
                one = rest(one)
                if one == ["fields"]:
                    continue
            out.append(one)
        return out

    return rest(part) + [["descriptions"] + sorted(texts - {""})]


def _netlist(path, version, before_8=False):
    result = kicad_run.run(version, ["sch", "export", "netlist", "-o", "OUT/x.net", path])
    if result.code or "x.net" not in result.files:
        raise kicad_run.KiCadError(result.text[-300:])
    tree = kicad_run._parse(result.files["x.net"].decode("utf-8"))
    lines = []
    for part in tree[1:]:
        if isinstance(part, list) and part[0] in ("components", "libparts", "nets", "groups", "variants"):
            tidy = _one_description if before_8 and part[0] == "components" else list
            lines += [part[0] + " " + str(tidy(_sorted_stamps(one))) for one in part[1:]]
    return sorted(lines)


def _sorted_stamps(node):
    """The uids of a part's units come in the order of the file: that says nothing."""
    if not isinstance(node, list):
        return node
    return node[:1] + sorted(node[1:]) if node[:1] == ["tstamps"] else [_sorted_stamps(one) for one in node]


def _erc(path, version):
    found = kicad_run.erc(path, version)
    return sorted(
        "%s %s %s %s" % (f["type"], f["severity"], f["sheet"], sorted((i["uuid"], i["text"], i["x"], i["y"]) for i in f["items"]))
        for f in found
    )


def _same(original, ours, ask):
    try:
        a = ask(original)
    except kicad_run.KiCadError as problem:
        a = "KiCad does not open the original: %s" % problem
    try:
        b = ask(ours)
    except kicad_run.KiCadError as problem:
        b = "KiCad does not open ours: %s" % problem
    if a == b or isinstance(a, str) and isinstance(b, str):
        return ""
    if isinstance(a, str) or isinstance(b, str):
        return b if isinstance(b, str) else a
    a, b = collections.Counter(a), collections.Counter(b)
    if len(a - b) == len(b - a) == 1:
        a, b = (next(iter(one)) for one in (a - b, b - a))
        start = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), 0)
        return "%s... ORIGINAL %s OURS %s" % (a[:60], a[max(0, start - 100) : start + 100], b[max(0, start - 100) : start + 100])
    differ = ["- " + one for one in (a - b)] + ["+ " + one for one in (b - a)]
    return "%d differ: %s" % (len(differ), "\n      ".join(one[:300] for one in sorted(differ, key=lambda s: s[2:])[:60]))


def check_library(path, with_kicad=True):
    text = Path(path).read_text("utf-8")
    first = sym.read(text)
    ours = sym.write(first)
    second = sym.read(ours)
    second.version = first.version
    answer = {"symbols": len(first.symbols), "same": second == first}
    answer["lost"] = missing(sexpr.parse(text), sexpr.parse(ours))
    if with_kicad:
        with tempfile.TemporaryDirectory(prefix="fission180-files-") as folder:
            goal = Path(folder) / "x.kicad_sym"
            goal.write_text(ours, "utf-8")
            answer["opens"] = kicad_run.opens(goal, 10 if first.version > pieces.KICAD_9 else 9)
    return answer


def projects(folder):
    """The root schematics under a folder: those with a .kicad_pro beside them (and any that stands alone)."""
    found = sorted(Path(folder).rglob("*.kicad_sch"))
    roots = [one for one in found if one.with_suffix(".kicad_pro").exists()]
    alone = [one for one in found if not list(one.parent.glob("*.kicad_pro")) and not list(one.parent.parent.glob("*.kicad_pro"))]
    return roots + alone


def main(argv):
    ask = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ask.add_argument("what", nargs="+", type=Path)
    ask.add_argument("--no-kicad", action="store_true")
    ask.add_argument("--quick", action="store_true")
    ask.add_argument("--show", type=int, default=5, help="how many differences to show for each")
    given = ask.parse_args(argv)
    todo = []
    for one in given.what:
        todo += projects(one) + sorted(one.rglob("*.kicad_sym")) if one.is_dir() else [one]
    bad = 0
    for path in todo:
        try:
            if path.suffix == ".kicad_sym":
                answer = check_library(path, not given.no_kicad)
            else:
                answer = check_schematic(path, not given.no_kicad, not given.quick)
        except (ValueError, UnicodeError) as problem:
            print("FAIL %s: %s: %s" % (path, type(problem).__name__, problem), flush=True)
            bad += 1
            continue
        lost = answer.pop("lost")
        wrong = [k for k, v in answer.items() if k in ("netlist", "erc", "opens") and v] + ["lost"] * bool(lost)
        wrong += ["same"] * (not answer["same"])
        bad += bool(wrong)
        print("%s %s: %s, %d nodes differ" % ("FAIL" if wrong else "ok  ", path.name, answer, len(lost)), flush=True)
        for one in lost[: given.show]:
            print("      " + one[:300])
    print("%d files, %d with differences" % (len(todo), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
