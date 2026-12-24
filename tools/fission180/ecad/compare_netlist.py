#!/usr/bin/env python3
"""Our netlist against kicad-cli's, for any number of KiCad projects: every net, its name and its pins, the pins' names and
kinds, and every part.

    FISSION180_KICAD_DIR=<unpacked KiCad> python3 tools/fission180/ecad/compare_netlist.py <folder or .kicad_sch> ...
        --all         show every difference, not the first eight of a design
        --keep DIR    keep KiCad's answers there and use them again (they depend on the files alone)

Ends with 1 when something differs. What is a difference on purpose is not hidden: docs/fission180/dev/tracks/electronics-vs-kicad.md."""

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO / "src/Mod/Fission180"), str(Path(__file__).parent)]

import kicad_run  # noqa: E402

from fission180.ecad import netlist  # noqa: E402
from fission180.ecad.kicad import sch  # noqa: E402


def roots(places):
    """The root schematics: of a folder, those that have a .kicad_pro of the same name."""
    for place in places:
        place = Path(place)
        if place.is_dir():
            yield from sorted(p.with_suffix(".kicad_sch") for p in place.rglob("*.kicad_pro") if p.with_suffix(".kicad_sch").exists())
        else:
            yield place


class Texts:
    """The files of a folder, read when they are asked for."""

    def __init__(self, folder):
        self.folder = Path(folder)

    def get(self, name, default=None):
        path = self.folder / name
        return path.read_text("utf-8") if path.is_file() else default


def project_data(path):
    pro = Path(path).with_suffix(".kicad_pro")
    try:
        return json.loads(pro.read_text("utf-8")) if pro.is_file() else {}
    except ValueError:
        return {}


def load(path):
    """(Schematic, the project's bus aliases)."""
    path = Path(path)
    schematic = sch.read(Texts(path.parent), path.name, path.stem)
    return schematic, project_data(path).get("schematic", {}).get("bus_aliases") or {}


def kept(folder, path, kind, ask):
    """ask() as JSON, from the folder of kept answers when nothing in the design's folder has changed."""
    if not folder:
        return json.loads(json.dumps(ask()))
    mark = hashlib.sha1(kind.encode())
    for one in sorted(path.parent.rglob("*.kicad_sch")) + sorted(path.parent.glob("*.kicad_pro")):
        mark.update(str(one).encode() + one.read_bytes())
    mark.update(str(path).encode())
    Path(folder).mkdir(parents=True, exist_ok=True)
    file = Path(folder) / (mark.hexdigest() + ".json")
    if not file.exists():
        file.write_text(json.dumps(ask()))
    return json.loads(file.read_text())


def kicads(path):
    """KiCad's netlist: {"nets": {name: [[ref, pin, kind, name]]}, "parts": {ref: {...}}, "xml": {name: [[ref, pin]]}}."""
    out = {"nets": {}, "parts": {}, "xml": {}}
    result = kicad_run.run(10, ["sch", "export", "netlist", "-o", "OUT/x.net", path])
    tree = kicad_run._parse(result.files["x.net"].decode("utf-8")) if "x.net" in result.files else None
    if tree is None:
        raise kicad_run.KiCadError(result.text[-300:])
    value, child = kicad_run._value, kicad_run._child
    for net in child(tree, "nets")[1:]:
        pins = [n for n in net if isinstance(n, list) and n[0] == "node"]
        out["nets"].setdefault(value(net, "name"), []).extend(
            [value(n, "ref"), value(n, "pin"), value(n, "pintype"), value(n, "pinfunction")] for n in pins
        )
    for part in child(tree, "components")[1:]:
        sheet = child(part, "sheetpath")
        stamps = [value(part, "tstamps")] if value(part, "tstamps") else [str(x) for x in child(part, "tstamps")[1:]]
        out["parts"][value(part, "ref")] = {
            "value": value(part, "value"), "footprint": value(part, "footprint"), "sheet": value(sheet, "names"),
            "path": value(sheet, "tstamps"), "uids": [str(x) for x in child(part, "tstamps")[1:]] or stamps,
        }
    from xml.etree import ElementTree

    result = kicad_run.run(10, ["sch", "export", "netlist", "--format", "kicadxml", "-o", "OUT/x.xml", path])
    for net in ElementTree.fromstring(result.files["x.xml"]).iter("net"):
        out["xml"].setdefault(net.get("name"), []).extend([n.get("ref"), n.get("pin")] for n in net.iter("node"))
    return out


# KiCad puts a checksum of its own in the name of a pin of a part that has no number yet; we put the start of its uid there
_NO_NUMBER = re.compile(r"\((\S*\?)-[0-9a-f]{8}-")


def plain(name):
    return _NO_NUMBER.sub(r"(\1-", name)


def compare(path, keep=None):
    """([text of a difference], nets, seconds that our netlist took)."""
    schematic, aliases = load(path)
    start = time.perf_counter()
    ours = netlist.build(schematic, aliases)
    took = time.perf_counter() - start
    theirs = kept(keep, Path(path).resolve(), "netlist 2", lambda: kicads(Path(path)))
    out = []

    def gather(nets, cut):
        found = {}
        for name, pins in nets.items():
            found.setdefault(plain(name), []).extend(tuple(pin[:cut]) for pin in pins)
        return {name: sorted(pins) for name, pins in found.items()}

    a, b = gather(ours.nets, 2), gather(theirs["nets"], 2)
    # KiCad's XML has the parts that are kept off the board, too, and leaves "/" as it is in names
    for name, pins in theirs["xml"].items():
        for ref, number in pins:
            got = plain(ours.pads.get((ref, number), "")).replace("{slash}", "/")
            if got != plain(name).replace("{slash}", "/"):
                out.append("XML: %s.%s is on %s here, KiCad says %s" % (ref, number, got or "nothing", name))
    by_pins = {tuple(pins): name for name, pins in a.items()}
    for name in sorted(b):
        if a.get(name) == b[name]:
            continue
        other = by_pins.get(tuple(b[name]))
        if other is not None:
            out.append("net %s is called %s here" % (name, other))
        else:
            have = set(a.get(name, ()))
            lost, more = sorted(set(b[name]) - have), sorted(have - set(b[name]))
            out.append("net %s: missing %s, too many %s" % (name, _pins(lost), _pins(more)))
    known = set(map(tuple, b.values()))
    out += ["net %s (%s) is not in KiCad's" % (name, _pins(a[name])) for name in sorted(a) if name not in b and tuple(a[name]) not in known]
    # what the pins do and are called (KiCad 10 writes "name_number")
    for name, pins in theirs["nets"].items():
        mine = {pin[:2]: pin[2:] for pin in ours.nets.get(name, ())}
        for ref, number, kind, called in pins:
            got = mine.get((ref, number))
            if got is None:
                continue
            words = {got[1], "%s_%s" % (got[1], number)} if got[1] else {"", number}
            if got[0] != kind or called not in words:
                out.append("pin %s.%s: %s %r here, KiCad says %s %r" % (ref, number, got[0], got[1], kind, called))
    mine = {ref: part for ref, part in ours.parts.items() if part.on_board}
    for ref in sorted(set(mine) ^ set(theirs["parts"])):
        out.append("part %s is only in %s netlist" % (ref, "our" if ref in mine else "KiCad's"))
    for ref in sorted(set(mine) & set(theirs["parts"])):
        part, other = mine[ref], theirs["parts"][ref]
        got = (part.value or "~", part.footprint, part.sheet_name)
        want = (other["value"], other["footprint"], other["sheet"])
        if got != want:
            out.append("part %s: %s here, KiCad says %s" % (ref, got, want))
        if other["uids"] and part.path.rsplit("/", 1)[1] not in other["uids"]:
            out.append("part %s: another symbol stands for it" % ref)
        if part.path.rsplit("/", 1)[0].rstrip("/") + "/" != other["path"]:
            out.append("part %s: sheet path %s here, KiCad says %s" % (ref, part.path, other["path"]))
    return out, len(b), took


def _pins(pins):
    return " ".join("%s.%s" % pin[:2] for pin in pins[:6]) + (" and %d more" % (len(pins) - 6) if len(pins) > 6 else "") or "none"


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("places", nargs="+")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--keep")
    given = parser.parse_args(argv)
    total = nets_all = designs = failed = 0
    for path in roots(given.places):
        try:
            found, nets, took = compare(path, given.keep)
        except Exception as problem:  # (one design that cannot be read must not end the list)
            failed += 1
            print("%-44s NOT COMPARED: %s" % (path.name[:44], str(problem).strip()[:200]))
            continue
        designs, total, nets_all = designs + 1, total + len(found), nets_all + nets
        print("%-44s %5d nets  %4d differences  %.2f s" % (path.name[:44], nets, len(found), took), flush=True)
        for text in found if given.all else found[:8]:
            print("    " + text[:240])
    print("%d designs, %d nets, %d differences, %d not compared" % (designs, nets_all, total, failed))
    return 1 if total or failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
