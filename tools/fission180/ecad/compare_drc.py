#!/usr/bin/env python3
"""Our design rule check against KiCad's on the same boards: which findings only one of them has.

    python3 tools/fission180/ecad/compare_drc.py board.kicad_pcb [more boards or folders]
        --version 9        KiCad 9 (KiCad 10 otherwise)
        --show 20          so many of the differences of each rule in full (3)
        --rule clearance   only this rule (can be given again)
        --parity           with the comparison of board and schematic
        --json out.json    everything, for another program
        --cache folder     keep KiCad's answers there, and take them from there next time

A finding is the same one when it has the same rule and is about the same things (their uuids). The board's rules come from
the .kicad_pro (and .kicad_dru) beside it, as KiCad takes them. Two of KiCad's habits are allowed for: it stops at 199
findings of one rule (then only what it does have is looked for in ours), and it calls a short with copper without a net
"clearance" or "shorting_items" by turns.

Every difference is explained in docs/fission180/dev/tracks/electronics-vs-kicad.md. Exit code 1: there are differences.
"""

import argparse
import collections
import hashlib
import json
import math
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src/Mod/Fission180")]

import kicad_run as kicad  # noqa: E402

from fission180.ecad import drc, model, place  # noqa: E402

MOST = 199  # KiCad's own limit of findings of one rule
PARITY = drc.PARITY_RULES
SAME = {"shorting_items": "clearance"}


def load(path):
    """The board with its project's rules, as a Design; with the schematic where it can be read."""
    from fission180.ecad.kicad import pcb, pro

    path = Path(path)
    design = model.new_design(path.stem)
    beside = path.with_suffix(".kicad_pro")
    if beside.exists():
        design.rules = pro.read(beside.read_text(encoding="utf-8"))
    custom = path.with_suffix(".kicad_dru")
    if custom.exists():
        design.rules.custom = custom.read_text(encoding="utf-8")
    found = pcb.load(path.read_text(encoding="utf-8"))
    design.board = found.board
    if not beside.exists() and getattr(found, "rules", None):  # (KiCad 5 kept its rules in the board's file)
        design.rules = found.rules
    return design


def with_schematic(path, design):
    from fission180.ecad.kicad import sch

    folder = Path(path).parent
    texts = {str(one.relative_to(folder)): one.read_text(encoding="utf-8") for one in folder.rglob("*.kicad_sch")}
    design.schematic = sch.read(texts, Path(path).stem + ".kicad_sch", Path(path).stem)


def theirs(path, version, parity, cache=None):
    """KiCad's findings; with a folder for them (`cache`) a board that has not changed is not asked about again."""
    beside = [Path(path).with_suffix(end) for end in (".kicad_pcb", ".kicad_pro", ".kicad_dru")]
    kept = None
    if cache:
        mark = hashlib.sha256(b"|".join(one.read_bytes() if one.exists() else b"" for one in beside)).hexdigest()[:24]
        kept = Path(cache) / ("%s-%d%s.json" % (mark, version, "p" if parity else ""))
        if kept.exists():
            return json.loads(kept.read_text(encoding="utf-8"))
    found = kicad.drc(path, version=version, parity=parity, libraries=False)
    found = [one for part in found.values() for one in part]
    if kept:
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(found), encoding="utf-8")
    return found


def names_of(path, design):
    """How to name what a finding is about, so that both sides use the same name: (for ours, for KiCad's). That is the
    uuid in the file; where the file gives none, or one twice, each program makes up its own: then the thing's place."""
    count = collections.Counter(re.findall(r'\((?:uuid|tstamp) "?([0-9a-f-]{36})', Path(path).read_text(encoding="utf-8")))
    spots = {}
    for footprint in design.board.footprints:
        spots[footprint.uid] = (footprint.x, footprint.y)
        for pad in footprint.pads:
            spots[pad.uid] = place.pad_position(footprint, pad)
        matrix = place.footprint_matrix(footprint)
        for one in footprint.graphics:
            if one.points:
                spots[one.uid] = place.apply(matrix, *one.points[0])
        for one in footprint.fields:
            spots[one.uid] = place.apply(matrix, one.x, one.y)
    for one in design.board.tracks:
        spots[one.uid] = (one.x1, one.y1)
    for one in design.board.vias:
        spots[one.uid] = (one.x, one.y)
    # (a zone with the id 0, as KiCad 4 wrote it: KiCad names any of them, so it is left out)
    zero = count["00000000-0000-0000-0000-000000000000"]
    new = {one.uid: "0" if zero else "new [%s]" % one.net for one in design.board.zones if not count[one.uid]}

    def ours(uid):
        if uid in new:
            return new[uid]
        spot = spots.get(uid)
        return uid if count[uid] == 1 or spot is None else _at(*spot)

    def other(item):
        if not count[item["uuid"]] and re.match("Zone|Teardrop", item["text"]):
            return "new [%s]" % (re.findall(r"\[(.*?)\]", item["text"]) or [""])[0]
        if not count[item["uuid"]] and re.search(r" on (Edge\.Cuts|Margin)", item["text"]):
            return "edge"
        if count[item["uuid"]] == 1 or not item["uuid"].strip("0-") or item["text"].startswith("Dimension"):
            return item["uuid"]
        return _at(round(item["x"] * 1e6), round(item["y"] * 1e6))

    return ours, other, {uid for uid in _edge_uids(design)} | {ours(uid) for uid in _edge_uids(design)} | {"edge"}


def _edge_uids(design):
    yield from (one.uid for one in design.board.graphics if one.layer in ("Edge.Cuts", "Margin"))
    yield from (one.uid for part in design.board.footprints for one in part.graphics if one.layer in ("Edge.Cuts", "Margin"))


def _at(x, y):
    return "at %.3f %.3f" % (x / 1e6, y / 1e6)


def things(names, rule, edges):
    """What a finding is about. Of the board's edge each program names one of the pieces that are too near: left out."""
    names = frozenset(name for name in names if name.strip("0-"))  # (all zeros: KiCad says "no second thing")
    return (names - edges or names) if "edge_clearance" in rule else names


def net_of(text):
    found = re.search(r"\[([^\]]*)\]", text)
    return found.group(1) if found else ""


PAIR = "diff_pair_uncoupled_length_too_long"


def _square(place):
    """The square of 0.02 mm that a place is in (one narrow place on several layers is one)."""
    return int(place[0] // 20_000), int(place[1] // 20_000)


def compare(path, version=10, rules=None, parity=False, cache=None):
    """{rule: {"both": n, "ours": [Finding], "theirs": [their finding], "cut": bool}}, and what else there is to say."""
    design = load(path)
    parity = parity and Path(path).with_suffix(".kicad_sch").exists()
    if parity:
        with_schematic(path, design)
    start = time.process_time()
    mine = drc.check(design, only=rules)
    notes, mine = mine.notes, mine + mine.accepted  # (KiCad gives the accepted ones too)
    taken = time.process_time() - start
    other = theirs(path, version, parity, cache)
    skipped = collections.Counter()
    name_ours, name_theirs, edges = names_of(path, design)
    ours_by, theirs_by = collections.defaultdict(dict), collections.defaultdict(dict)
    count = collections.Counter(one["type"] for one in other)
    middles = {}
    net_of = {one.uid: one.net for one in design.board.tracks}
    for one in mine:
        if one.rule == "connection_width":
            middles.setdefault(_square(one.place), one)
        elif one.rule == PAIR:
            ours_by[PAIR][frozenset(net_of.get(uid, uid) for uid in one.items)] = one
        elif parity or one.rule not in PARITY:
            ours_by[one.rule][things(map(name_ours, one.items), one.rule, edges)] = one
    for one in other:
        rule = one["type"]
        if rules and rule not in rules:
            continue
        if rule not in drc.SEVERITIES or (rule in PARITY and not parity):
            skipped[rule] += 1
            continue
        if rule == "connection_width":  # KiCad names what is beside the narrow place, we name the pour: matched by place
            spot = [sum(item[k] for item in one["items"]) / len(one["items"]) * 1e6 for k in "xy"]
            x, y = _square(spot)
            here = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (x + dx, y + dy) in middles]
            if not here:  # (with nothing beside it KiCad names the pour, whose own place is far away: by the width then)
                wide = re.search(r"actual ([\d.]+) mm", one["text"])
                here = [k for k, found in middles.items() if wide and abs(found.value / 1e6 - float(wide[1])) < 0.0001][:1]
            key = min(here, key=lambda k: math.dist(middles[k].place, spot)) if here else (x, y)
            theirs_by[rule][frozenset([key])] = one
            continue
        if rule == PAIR:  # (one finding for a pair: which of its tracks are named is no matter)
            theirs_by[rule][frozenset(net_of.get(item["uuid"], item["uuid"]) for item in one["items"])] = one
            continue
        theirs_by[rule][things(map(name_theirs, one["items"]), rule, edges)] = one
    if middles:
        ours_by["connection_width"] = {frozenset([key]): one for key, one in middles.items()}
    out = {}
    lines = {}
    for rule in sorted(set(ours_by) | set(theirs_by)):
        if rule == "unconnected_items":
            lines[rule] = _by_net(mine, other)
            continue
        a, b = ours_by[rule], theirs_by[rule]
        loose = SAME.get(rule, None) or next((k for k, v in SAME.items() if v == rule), None)
        both = set(a) & set(b)
        only_a = [a[key] for key in a if key not in b and key not in theirs_by.get(loose, {})]
        only_b = [b[key] for key in b if key not in a and key not in ours_by.get(loose, {})]
        renamed = len(a) - len(both) - len(only_a)
        _same_but_for_the_place(only_a, only_b, a, b, both, name_ours)
        out[rule] = {"both": len(both), "ours": only_a, "theirs": only_b, "cut": count[rule] >= MOST, "renamed": renamed}
    return {"rules": out, "nets": lines, "skipped": dict(skipped), "seconds": taken, "notes": notes,
            "parts": len(design.board.footprints), "tracks": len(design.board.tracks)}


def _same_but_for_the_place(only_a, only_b, a, b, both, ours):
    """Where a file gives one uuid twice, the two programs may tell the two things apart another way: what is left and has
    the rest in common is the same finding."""
    keys_a, keys_b = {id(one): key for key, one in a.items()}, {id(one): key for key, one in b.items()}
    for one in list(only_a):
        for other in list(only_b):
            differ, shared = keys_a[id(one)] ^ keys_b[id(other)], keys_a[id(one)] & keys_b[id(other)]
            opening = one.rule == "solder_mask_bridge" and len(one.items) == 3  # (ours names both things that it bares)
            alone = one.rule == "silk_over_copper" and len(keys_b[id(other)]) == 1  # (KiCad names no pad when it looks at the mask)
            if shared and (alone or all(name.startswith("at ") for name in differ) or opening and ours(one.items[0]) in shared):
                only_a.remove(one)
                only_b.remove(other)
                both.add(keys_a[id(one)])
                if opening:  # (KiCad has a line for each piece of the second net, we have one for the net)
                    only_b[:] = [more for more in only_b if ours(one.items[0]) not in keys_b[id(more)]]
                break


def _by_net(mine, other):
    """How many connections are missing, net by net, where the two do not agree: {net: (ours, theirs)}."""
    ours, others = collections.Counter(), collections.Counter()
    for one in mine:
        if one.rule == "unconnected_items":
            ours[one.text.split(" is not connected yet")[0]] += 1
    for one in other:
        if one["type"] == "unconnected_items":
            others[net_of(one["items"][0]["text"])] += 1
    return {"ours": sum(ours.values()), "theirs": sum(others.values()),
            "nets": {net: (ours[net], others[net]) for net in sorted(set(ours) | set(others)) if ours[net] != others[net]}}


def tell(name, found, show):
    differences = 0
    print("== %s: %d parts, %d tracks, ours took %.1f s" % (name, found["parts"], found["tracks"], found["seconds"]))
    for rule, one in found["rules"].items():
        cut = one["cut"] and "  (KiCad stopped at %d)" % MOST or ""
        more = 0 if one["cut"] else len(one["ours"])
        differences += more + len(one["theirs"])
        print("   %-28s both %4d   only ours %4d   only KiCad %4d%s%s" % (
            rule, one["both"], len(one["ours"]), len(one["theirs"]), cut,
            "  (%d under another name)" % one["renamed"] if one["renamed"] else ""))
        for finding in [] if one["cut"] else one["ours"][:show]:
            print("        ours:  %s  at %s %s %s" % (finding.text, _spot(finding.place), finding.layer, " ".join(finding.items)))
        for finding in one["theirs"][:show]:
            print("        KiCad: %s | %s" % (finding["text"], " | ".join(
                "%s (%s, %s) %s" % (item["text"], item["x"], item["y"], item["uuid"]) for item in finding["items"])))
    nets = found["nets"].get("unconnected_items")
    if nets:
        print("   %-28s ours %d, KiCad %d" % ("unconnected_items", nets["ours"], nets["theirs"]))
        differences += len(nets["nets"])
        for net, (a, b) in list(nets["nets"].items())[: max(show, 3)]:
            print("        %s: ours %d, KiCad %d" % (net or "(no net)", a, b))
    for rule, number in sorted(found["skipped"].items()):
        print("   %-28s KiCad %d: not compared (%s)" % (rule, number, drc.NOT_CHECKED.get(rule, "needs the schematic: --parity")))
    for note in found["notes"][:5]:
        print("   note: %s" % note)
    return differences


def _spot(place):
    return "(%.4f, %.4f)" % (place[0] / 1e6, place[1] / 1e6) if place else "-"


def boards_of(names):
    for name in names:
        path = Path(name)
        yield from sorted(path.rglob("*.kicad_pcb")) if path.is_dir() else [path]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("boards", nargs="+")
    parser.add_argument("--version", type=int, default=10)
    parser.add_argument("--show", type=int, default=3)
    parser.add_argument("--rule", action="append")
    parser.add_argument("--parity", action="store_true")
    parser.add_argument("--json")
    parser.add_argument("--cache")
    asked = parser.parse_args()
    total, kept = 0, {}
    for path in boards_of(asked.boards):
        found = compare(path, asked.version, set(asked.rule) if asked.rule else None, asked.parity, asked.cache)
        total += tell(path.stem, found, asked.show)
        kept[str(path)] = {
            "seconds": found["seconds"], "skipped": found["skipped"], "unconnected": found["nets"].get("unconnected_items"),
            "rules": {rule: {"both": one["both"], "cut": one["cut"], "ours": [vars(f) for f in one["ours"]], "theirs": one["theirs"]}
                      for rule, one in found["rules"].items()}}
    print("%d differences" % total)
    if asked.json:
        Path(asked.json).write_text(json.dumps(kept, indent=1, default=str), encoding="utf-8")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
