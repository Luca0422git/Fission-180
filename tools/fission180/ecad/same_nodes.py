#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Is all of a KiCad board or footprint file still there after Fission 180 has read and written it?

    python3 tools/fission180/ecad/same_nodes.py board.kicad_pcb ...       reads and writes each, compares the two texts
    python3 tools/fission180/ecad/same_nodes.py --files old.kicad_pcb new.kicad_pcb

The files are compared as bags of nested (...): the order, the layout and the way a number is written do not count, nor
does what means the same (SILENT). For files of KiCad 9 and newer: older ones have another notation (compare those with
KiCad's own upgrade: kicad_run.upgrade)."""

import collections
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src/Mod/Fission180"))

from fission180.ecad.kicad import mod, pcb, sexpr  # noqa: E402

# what says nothing: the same as not being there
SILENT = {
    "hide no", "locked no", "bold no", "italic no", "unlocked no", "remove_unused_layers no", "keep_end_layers no",
    "knockout no", "fill no", "fill none", "island_removal_mode 0", "net 0", "net ", "filled_areas_thickness no", "attr", "chamfer",
    "aux_axis_origin 0 0", "grid_origin 0 0", "free no", "stroke", "options", "net_name ", "tenting none none",
    "legacy_teardrops no", "dielectric_constraints no", "solder_mask_min_width 0", "chamfer_ratio 0", "smoothing none",
    "island no", "opacity 1", "title_block", "priority 0", "island_area_min 0", "thermal_width 0", "thermal_gap 0",
}
NOT_COMPARED = {"generator", "generator_version"}
# KiCad leaves these out of a zone that has none of it; we write our default
ADDED = {"thermal_gap", "thermal_bridge_width", "uuid"}


def _number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    return value if abs(value) < 1e15 else None


def normal(node, nets, inside=""):
    """A node as (name, values, sorted children), or None where it says nothing."""
    head, values, kids = str(node[0]), [], []
    for one in node[1:]:
        if isinstance(one, list):
            if one and not isinstance(one[0], list):
                made = normal(one, nets, head)
                if made is not None:
                    kids.append(made)
        elif isinstance(one, sexpr.Quoted):
            values.append(str(one))
        else:
            value = _number(one)
            values.append(one if value is None else "%g" % round(value, 6) if abs(value) < 1 else ("%.6f" % value).rstrip("0").rstrip("."))
    if head in NOT_COMPARED:
        return None
    values = ["0" if x == "-0" else x for x in values]
    if head == "at" and len(values) > 2:
        turned = _number(values[2])
        if turned is not None:
            values[2] = ("%.4f" % (turned % 360 % 360)).rstrip("0").rstrip(".")
            if values[2] in ("0", "360"):
                values.pop()
    if head == "net" and inside != "kicad_pcb" and values:
        first = node[1]
        values = [values[1] if len(values) > 1 else str(first) if isinstance(first, sexpr.Quoted) else nets.get(first, first)]
        if values == ["0"]:
            values = [""]
    if head == "net" and inside == "kicad_pcb":
        values = values[1:]
    if head == "type" and inside == "stroke" and values == ["default"]:
        values = ["solid"]
    if head == "data":
        values = ["".join(values)]
    if head == "layers" and inside == "zone":
        values = sorted(["B.Cu", "F.Cu"] if values == ["F&B.Cu"] else values)
    if head == "tenting" and inside == "via" and all(kid[1] == ("none",) for kid in kids) and not values:
        return None
    if not kids and " ".join([head] + values) in SILENT:
        return None
    if head == "attr" and inside == "footprint":
        values = sorted(values)
    if not (head in ("pts", "stackup") or (head == "layer" and inside == "stackup")):
        kids.sort(key=repr)
    return head, tuple(values), tuple(kids)


def _flat(text):
    node = sexpr.parse(text.replace(")filter_ratio ", ")(filter_ratio "))
    nets = {str(x[1]): str(x[2]) for x in sexpr.children(node, "net") if len(x) > 2}
    return normal(node, nets)


def differences(first, second, where=""):
    """[(where, what only the first has, what only the second has)] of two normal nodes."""
    if first == second:
        return []
    if first[0] != second[0]:
        return [(where, first, second)]
    where = "%s/%s" % (where, first[0])
    out = []
    if first[1] != second[1]:
        out.append((where, first[1], second[1]))
    mine, theirs = collections.Counter(first[2]), collections.Counter(second[2])
    gone, new = list((mine - theirs).elements()), list((theirs - mine).elements())
    left = []
    for one in gone:  # (the most alike of the same name is taken for the same thing)
        name = _name(one)
        twin = next((x for x in new if _name(x) == name), None) or next(
            (x for x in new if x[0] == one[0] and len(new) < 200 and x[1] == one[1]), None
        ) or (next((x for x in new if x[0] == one[0]), None) if sum(x[0] == one[0] for x in gone) == 1 else None)
        if twin is not None:
            new.remove(twin)
            out += differences(one, twin, where)
        else:
            left.append(one)
    out += [(where, one, None) for one in left]
    out += [(where, None, one) for one in new if one[0] not in ADDED]
    return out


def _name(one):
    for kid in one[2]:
        if kid[0] == "uuid":
            return one[0], kid[1]
    return one[0], one[1][:2] if one[0] == "property" else one[1], one[2] if one[0] == "xy" else ()


def compare(old, new):
    """What differs; a uuid that the old file has twice (KiCad's files do) is a new one the second time: that is right."""
    twice = {uid for uid, count in collections.Counter(re.findall(r'\(uuid "([^"]+)"\)', old)).items() if count > 1}
    out = []
    for where, first, second in differences(_flat(old), _flat(new)):
        if where.endswith("/uuid") and first and first[0] in twice:
            continue
        out.append((where, first, second))
    return out


def through(path):
    """(differences, notes, seconds to read, seconds to write) of one file through our reader and writer."""
    text = Path(path).read_text(encoding="utf-8")
    start = time.time()
    if str(path).endswith(".kicad_mod"):
        thing, notes = mod.load(text)
        middle = time.time()
        made, more = mod.save(thing)
    else:
        found = pcb.load(text)
        thing, notes = found.board, found.notes
        middle = time.time()
        made, more = pcb.save(thing)
    end = time.time()
    return compare(text, made), notes + more, middle - start, end - middle


def _short(one):
    text = repr(one)
    return text if len(text) < 300 else text[:300] + "..."


def main(argv):
    if argv[:1] == ["--files"]:
        pairs = [(argv[1], compare(Path(argv[1]).read_text(encoding="utf-8"), Path(argv[2]).read_text(encoding="utf-8")), [])]
    else:
        pairs = ((path,) + through(path)[:2] for path in argv)
    bad = 0
    for path, found, notes in pairs:
        print("%s: %s" % (path, "%d differences" % len(found) if found else "the same"), notes or "")
        kinds = collections.Counter()
        for where, first, second in found:
            key = (where, first[0] if first else None, second[0] if second else None)
            kinds[key] += 1
            if kinds[key] <= 2:
                print("   ", where, "| was:", _short(first), "| is:", _short(second))
        for key, count in kinds.items():
            if count > 2:
                print("    %d of %s" % (count, key))
        bad += bool(found)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
