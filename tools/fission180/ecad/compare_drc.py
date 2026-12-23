#!/usr/bin/env python3
"""Our design rule check against KiCad's on the same boards: which findings only one of them has.

    python3 tools/fission180/ecad/compare_drc.py board.kicad_pcb [more boards or folders]
        --version 9        KiCad 9 (KiCad 10 otherwise)
        --show 20          so many of the differences of each rule in full (3)
        --rule clearance   only this rule (can be given again)
        --parity           with the comparison of board and schematic
        --json out.json    everything, for another program

A finding is the same one when it has the same rule and is about the same things (their uuids). The board's rules come from
the .kicad_pro (and .kicad_dru) beside it, as KiCad takes them. Two of KiCad's habits are allowed for: it stops at 199
findings of one rule (then only what it does have is looked for in ours), and it calls a short with copper without a net
"clearance" or "shorting_items" by turns.

Every difference is explained in docs/fission180/dev/tracks/electronics-vs-kicad.md. Exit code 1: there are differences.
"""

import argparse
import collections
import json
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "src/Mod/Fission180")]

import kicad_run as kicad  # noqa: E402

from fission180.ecad import drc, model  # noqa: E402

MOST = 199  # KiCad's own limit of findings of one rule
PARITY = ("missing_footprint", "extra_footprint", "net_conflict", "duplicate_footprints")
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
    design.board = pcb.read(path.read_text(encoding="utf-8"))
    return design


def with_schematic(path, design):
    from fission180.ecad.kicad import project

    whole, _report = project.open_project(str(Path(path).with_suffix(".kicad_pro")))
    design.schematic = whole.schematic


def theirs(path, version, parity):
    found = kicad.drc(path, version=version, parity=parity, libraries=False)
    return [one for part in found.values() for one in part]


def things(uids):
    return frozenset(uid for uid in uids if uid)


def net_of(text):
    found = re.search(r"\[([^\]]*)\]", text)
    return found.group(1) if found else ""


def compare(path, version=10, rules=None, parity=False):
    """{rule: {"both": n, "ours": [Finding], "theirs": [their finding], "cut": bool}}, and what else there is to say."""
    design = load(path)
    if parity:
        with_schematic(path, design)
    start = time.perf_counter()
    mine = drc.check(design, only=rules)
    taken = time.perf_counter() - start
    other = theirs(path, version, parity)
    skipped = collections.Counter()
    ours_by, theirs_by = collections.defaultdict(dict), collections.defaultdict(dict)
    count = collections.Counter(one["type"] for one in other)
    for one in mine:
        if parity or one.rule not in PARITY:
            ours_by[one.rule][things(one.items)] = one
    for one in other:
        rule = one["type"]
        if rules and rule not in rules:
            continue
        if rule not in drc.SEVERITIES or (rule in PARITY and not parity):
            skipped[rule] += 1
            continue
        theirs_by[rule][things(item["uuid"] for item in one["items"])] = one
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
        out[rule] = {"both": len(both), "ours": only_a, "theirs": only_b, "cut": count[rule] >= MOST, "renamed": renamed}
    return {"rules": out, "nets": lines, "skipped": dict(skipped), "seconds": taken, "notes": mine.notes,
            "parts": len(design.board.footprints), "tracks": len(design.board.tracks)}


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
    asked = parser.parse_args()
    total, kept = 0, {}
    for path in boards_of(asked.boards):
        found = compare(path, asked.version, set(asked.rule) if asked.rule else None, asked.parity)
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
