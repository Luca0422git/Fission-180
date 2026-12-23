#!/usr/bin/env python3
"""Our electrical rule check against kicad-cli's, finding by finding, for any number of KiCad projects.

    FISSION180_KICAD_DIR=<unpacked KiCad> python3 tools/fission180/ecad/compare_erc.py <folder or .kicad_sch> ...
        --all         show every difference, not the first twelve of a design
        --keep DIR    keep KiCad's reports there and use them again
        --rule NAME   only this rule (may be given again)

A finding is the same when the rule, how bad it is, the sheet and the things it is about are the same. Two groups are counted
apart: KiCad's rules that we do not check (erc.NOT_CHECKED, and those that ask for the libraries installed beside KiCad),
and what kicad-cli does not check itself (OURS). Every other difference is explained in
docs/fission180/dev/tracks/electronics-vs-kicad.md, "ERC". Ends with 1 when there is one."""

import argparse
import collections
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import compare_netlist as files  # noqa: E402  (it puts our own code on the path, too)
import kicad_run  # noqa: E402

from fission180.ecad import erc, model, netlist  # noqa: E402
from fission180.ecad.kicad import pro  # noqa: E402

LIBRARIES = {"lib_symbol_issues", "footprint_link_issues", "footprint_filter"}
# found by us; kicad-cli says nothing of them (KiCad's window wants the numbers in order before it starts the ERC)
OURS = set(erc.OURS) | {"duplicate_reference", "unannotated", "extra_units", "unit_value_mismatch"}
PIN = re.compile(r"^Symbol (\S+) (?:Hidden )?[Pp]in +(\S*?)(?: ?\[.*)?$")


LABEL = re.compile(r"^(?:Global |Hierarchical )?Label '(.*)'$", re.S)
# about two names: which of the labels with these names is meant is chance, and KiCad says it again for each of them
NAMES = {"multiple_net_names", "same_local_global_label", "similar_labels", "similar_label_and_power", "similar_power"}


def _called(pin):
    return "%s.%s" % (pin.reference, pin.pin.number)


class Spy(erc._Check):
    """The check that also keeps, for every finding, the things as KiCad's report names them."""

    def add(self, rule, text, use, items, place, about="", level=None):
        before = len(self.found)
        super().add(rule, text, use, items, place, about, level)
        if len(self.found) > before:
            pins = [one for one in items if isinstance(one, netlist.PinAt)]
            things = ["%s.%s" % (one.reference, one.pin.number) if isinstance(one, netlist.PinAt) else one.uid for one in items]
            self.found[-1].things = things
            if rule == "endpoint_off_grid":
                self.found[-1].things = [one.symbol.uid if one in pins else one.uid for one in items]
            if rule == "no_connect_connected" and len(items) > 1 and isinstance(items[1], model.NoConnect):  # (which of the pins, too)
                self.found[-1].things = [items[1].uid]
            if rule == "label_multiple_wires":  # (which of the wires is named, is chance)
                self.found[-1].things = [items[0].uid]
            if rule == "net_not_bus_member":
                self.found[-1].things = [next(g.net for g in self.nets.groups if g.use is use and items[0] in g.entries)]
            if rule in NAMES:
                self.found[-1].things = [one.power_name if one in pins else one.text for one in items]

    @staticmethod
    def powers_of(check):
        """{"#PWR01.1": "GND"}: what the power symbols are called, for KiCad's report that names only the symbol (and the parts' uids)."""
        pins = [pin for group in check.nets.groups for pin in group.pins]
        return {_called(pin): pin.power_name for pin in pins if pin.power_name} | {
            (_called(pin), round(pin.x / 1e6, 3), round(pin.y / 1e6, 3)): pin.symbol.uid for pin in pins
        }


def load(path):
    schematic, _aliases = files.load(path)
    design = model.Design(schematic=schematic)
    beside = Path(path).with_suffix(".kicad_pro")
    if beside.is_file():
        design.rules = pro.read(beside.read_text("utf-8"))
    return design


def ours(path):
    design = load(path)
    start = time.perf_counter()
    spy = Spy(design, footprints=False)
    found = spy.run()
    names = {use.path: use.name for use in spy.nets.uses}
    files_ = {use.path: use.file for use in spy.nets.uses}
    took = time.perf_counter() - start
    out = [(f.rule, f.severity, names[f.sheet], tuple(sorted(set(f.things))), f.text, f.place, files_[f.sheet]) for f in found]
    return _once(out), took, spy.powers_of(spy)


def _once(found):
    """The findings about names once for each pair of names."""
    out, seen = [], set()
    for f in found:
        key = (f[0], f[2] if f[0] == "multiple_net_names" else "", f[3])
        if f[0] in NAMES:
            if key in seen:
                continue
            seen.add(key)
            f = (f[0], f[1], key[1], *f[3:])
        out.append(f)
    return out


def kicads(path, keep=None, powers=None):
    raw = files.kept(keep, Path(path).resolve(), "erc 2", lambda: kicad_run.erc(path, libraries=False))
    out = []
    for f in raw:
        if f["excluded"]:
            continue
        things = []
        for one in f["items"]:
            if one["text"].startswith("Field "):  # (the part it belongs to is named, too)
                continue
            match = PIN.match(one["text"])
            label = LABEL.match(one["text"]) if f["type"] in NAMES else None
            thing = "%s.%s" % match.groups() if match else label.group(1) if label else one["uuid"]
            if f["type"] in NAMES:
                thing = (powers or {}).get(thing, thing)
            elif f["type"] == "endpoint_off_grid" and match:  # (one finding for a part: which of its pins is named, is chance)
                thing = (powers or {}).get((thing, round(one["x"], 3), round(one["y"], 3)), thing)
            things.append(thing)
        if f["type"] == "no_connect_connected" and f["items"][-1]["text"] == "No Connect":
            things = [f["items"][-1]["uuid"]]
        if f["type"] == "label_multiple_wires":
            things = things[:1]
        if f["type"] == "net_not_bus_member":  # (which of the places where the net leaves the bus is named, too)
            things = [f["text"].split(" is graphically")[0][4:]]
        place = (f["items"][0]["x"], f["items"][0]["y"]) if f["items"] else None
        text = f["text"] + " " + str([one["text"] for one in f["items"]])
        out.append((f["type"], f["severity"], f["sheet"], tuple(sorted(set(things))), text, place))
    return _once(out)


def compare(path, keep=None):
    """(only KiCad's, only ours, same, seconds): lists of findings."""
    mine, took, powers = ours(path)
    theirs = kicads(path, keep, powers)

    def left(one, two):
        count = collections.Counter(f[:4] for f in two)
        out = []
        for f in one:
            if count[f[:4]] > 0:
                count[f[:4]] -= 1
            else:
                out.append(f)
        return out

    missing, extra = left(theirs, mine), left(mine, theirs)
    # (kicad-cli files some findings of the lower sheets under "/": the things they are about have uids, which are enough)
    for f in list(missing):
        same = next((g for g in extra if f[2] == "/" and g[:2] == f[:2] and g[3] == f[3]), None)
        if same:
            missing.remove(f)
            extra.remove(same)
    # (and it says a thing on a sheet that is used several times once, we say it for each place)
    told = {(f[0], f[3]) for f in theirs if f[0] not in NAMES}
    same = {(f[0], f[5], f[6]) for f in mine if f not in extra}  # (the nets have another name at each place)
    extra = [f for f in extra if (f[0], f[3]) not in told and (f[0], f[5], f[6]) not in same]
    return missing, extra, len(theirs) - len(missing), took


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("places", nargs="+")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--keep")
    parser.add_argument("--rule", action="append")
    parser.add_argument("--skip", action="append", help="leave out designs with this in their path")
    given = parser.parse_args(argv)
    aside = set(erc.NOT_CHECKED) | LIBRARIES
    total, failed, set_aside, both = collections.Counter(), 0, collections.Counter(), collections.Counter()
    for path in files.roots(given.places):
        if any(word in str(path) for word in given.skip or ()):
            continue
        try:
            missing, extra, same, took = compare(path, given.keep)
        except Exception as problem:  # (one design that cannot be read must not end the list)
            failed += 1
            print("%-44s NOT COMPARED: %s" % (path.name[:44], str(problem).strip()[:200]))
            continue
        lines = []
        for sign, many, apart in (("KiCad", missing, aside), ("ours ", extra, OURS | LIBRARIES)):
            for f in many:
                if f[0] in apart:
                    set_aside[sign + " " + f[0]] += 1
                elif not given.rule or f[0] in given.rule:
                    total[sign + " " + f[0]] += 1
                    lines.append("%s %s %s | %s | %s | %s %s" % (sign, f[0], f[1], f[2], f[4], f[5], ""))
        both["the same"] += same
        print("%-44s %5d the same  %4d differences  %.2f s" % (path.name[:44], same, len(lines), took), flush=True)
        for text in lines if given.all else lines[:12]:
            print("    " + text[:300])
    print("\n%d findings the same, %d not, %d designs not compared" % (both["the same"], sum(total.values()), failed))
    for name, count in sorted(total.items()):
        print("  %-50s %d" % (name, count))
    print("set aside:")
    for name, count in sorted(set_aside.items()):
        print("  %-50s %d" % (name, count))
    return 1 if total or failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
