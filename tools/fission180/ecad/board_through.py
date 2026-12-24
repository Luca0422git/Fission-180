#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Does KiCad see the same board after Fission 180 has read and written it?

    python3 tools/fission180/ecad/board_through.py [--version 9|10] [--keep folder] board.kicad_pcb ...

Reads and writes each board (ecad/kicad/pcb.py), then has kicad-cli make its DRC report, Gerber, drill and position
files of the original and of ours and compares them, dates and file names apart. The project file and the custom rules
beside the board go along. Prints one line for each board and each difference; ends with 1 when there is one."""

import argparse
import collections
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2] / "src/Mod/Fission180"))

import kicad_run as kicad  # noqa: E402
from fission180.ecad.kicad import mod, pcb, pro, sexpr  # noqa: E402

_DATES = re.compile(r"^(%TF\.CreationDate|%TF\.GenerationSoftware|%TF\.ProjectId|G04 Created|G04 #@! TF\.(Creation|Generation|ProjectId)|; DRILL file|; #@! TF\.(Creation|Generation)|;  *TF|\{?.*\"(CreationDate|GUID|Version)\")")


SHOWN = 3


def _lines(data):
    lines = [line for line in data.decode("utf-8", "replace").splitlines() if not _DATES.match(line)]
    return [_name(line) if '"Path"' in line else line for line in lines]


_TITLES = {
    "Adhesive": "Adhes", "Silkscreen": "SilkS", "Courtyard": "CrtYd", "User_Comments": "Cmts_User",
    "User_Drawings": "Dwgs_User", "User_Eco1": "Eco1_User", "User_Eco2": "Eco2_User",
    "Eco1.User": "Eco1_User", "Eco2.User": "Eco2_User", "Cmts.User": "Cmts_User", "Dwgs.User": "Dwgs_User",
}


def _name(path):
    """KiCad names a file after the layer's title; old boards had none, and KiCad gives them these when it saves."""
    out = str(path)
    for title, name in _TITLES.items():
        out = out.replace(title, name)
    return out


def _nearly(gone, new, most=100):
    """The most nanometres by which the lines differ when they are the same but for that, else 0. (KiCad 5 stored arcs as
    centre and angle; as three whole points they are off by a nanometre here and there.)"""
    number = re.compile(r"-?\d+")
    sides = []
    for bag in (gone, new):
        shapes = collections.defaultdict(list)
        for line in bag.elements():
            shapes[number.sub("#", line)].append([int(x) for x in number.findall(line)])
        sides.append(shapes)
    if {k: len(v) for k, v in sides[0].items()} != {k: len(v) for k, v in sides[1].items()}:
        return 0
    worst = 0
    for shape, lines in sides[0].items():
        left = sides[1][shape]
        for line in lines:
            best = min(left, key=lambda other: max((abs(a - b) for a, b in zip(line, other)), default=0))
            worst = max(worst, max((abs(a - b) for a, b in zip(line, best)), default=0))
            left.remove(best)
    return worst if 0 < worst <= most else 0


def _looks_the_same(a, b):
    """The lines of two Gerber files whose texts differ: "" when their pictures do not, by 0.01 mm; else what differs."""
    import compare_gerbers

    from fission180.ecad import gerber_read

    answer = compare_gerbers.compare(*(gerber_read.read("\n".join(one)) for one in (a, b)), tolerance=0.01)
    if answer.same and not answer.problems:
        return ""
    return "%.4f mm2 only before, %.4f only after, at %s" % (answer.only_a, answer.only_b, answer.places[:2])


def _uids(text):
    return collections.Counter(re.findall(r'\((?:uuid|tstamp) "?([^")]+)"?\)', text))


def _drc(path, version, known):
    """`known`: the uuids to compare; one that a file has twice is a new one in ours, one that it lacks is made."""
    found = kicad.drc(path, version=version, libraries=False)
    out = collections.Counter()
    for part, findings in found.items():
        for one in findings:
            items = tuple(sorted((_name(re.sub(r"\bUser\.", "User_", x["text"])), x["uuid"] if x["uuid"] in known else "", x["x"], x["y"]) for x in one["items"] if x["uuid"].strip("0-")))
            said = re.sub(r"\(nets (.*) and (.*)\)", lambda m: "(nets %s and %s)" % tuple(sorted(m.groups())), one["text"])
            out[(part, one["type"], one["severity"], said, one["excluded"], items)] += 1
    return out


def _files(path, version):
    with tempfile.TemporaryDirectory(prefix="fission180-through-") as folder:
        folder = Path(folder)
        kicad.gerbers(path, folder / "gerber", version=version)
        kicad.drill(path, folder / "drill", version=version)
        out = {_name(p.relative_to(folder)): _lines(p.read_bytes()) for p in sorted(folder.rglob("*")) if p.is_file()}
    out["positions"] = ["%s" % sorted(row.items()) for row in kicad.pos(path, version=version)]
    return out


def compare(path, version, drc=True):
    """[sentences]: what is not the same."""
    path = Path(path).resolve()
    text = path.read_text(encoding="utf-8")
    found = pcb.load(text)
    made, notes = pcb.save(found.board)
    out = []
    with tempfile.TemporaryDirectory(prefix="fission180-boards-") as folder:
        sides = []
        for name in ("was", "is"):
            side = Path(folder) / name
            side.mkdir()
            for extra in list(path.parent.glob(path.stem + ".kicad_pro")) + list(path.parent.glob(path.stem + ".kicad_dru")):
                shutil.copy(extra, side)
            sides.append(side / path.name)
        if ")filter_ratio " in text:  # (a slip of some KiCad 9: KiCad itself does not open such a file)
            text = text.replace(")filter_ratio ", ")(filter_ratio ")
            out.append("(KiCad does not open the original: its missing bracket was put in)")
        sides[0].write_text(text, encoding="utf-8")
        sides[1].write_text(made, encoding="utf-8")
        project = sides[1].with_suffix(".kicad_pro")
        if found.rules is not None:  # (KiCad 5 had the net classes and limits in the board)
            if project.exists():
                kept = pro.read(project.read_text(encoding="utf-8"))
                kept.classes, kept.assignments = found.rules.classes, found.rules.assignments
                found.rules.project, found.rules.severities = kept.project, kept.severities
            project.write_text(pro.write(found.rules, path.stem), encoding="utf-8")
        first, second = (_files(side, version) for side in sides)
        for name in sorted(set(first) | set(second)):
            a, b = first.get(name), second.get(name)
            if a == b:
                continue
            if a is None or b is None:
                out.append("%s is only there %s" % (name, "before" if b is None else "after"))
            elif sorted(a) == sorted(b):
                out.append("%s: the same lines in another order" % name)
            else:
                gone, new = collections.Counter(a) - collections.Counter(b), collections.Counter(b) - collections.Counter(a)
                off = _nearly(gone, new) if name.startswith("gerber") else 0
                if off:
                    out.append("(%s: rounding, %d nm)" % (name[7:], off))
                    continue
                seen = _looks_the_same(a, b) if name.startswith("gerber") and not name.endswith("gbrjob") else "?"
                if not seen:
                    out.append("(%s: other lines, the same picture)" % name[7:])
                    continue
                if seen != "?":
                    out.append("%s: %s" % (name, seen))
                    continue
                out.append(
                    "%s: %d lines only before, %d only after, as %s / %s"
                    % (name, sum(gone.values()), sum(new.values()), list(gone)[:3], list(new)[:3])
                )
        if drc:
            before, after = _uids(text), _uids(made)
            known = {uid for uid, count in before.items() if count == 1 and after[uid] == 1}
            a, b = (_drc(side, version, known) for side in sides)
            gone, new = a - b, b - a
            if gone or new:
                kinds = collections.Counter(), collections.Counter()
                for index, bag in enumerate((gone, new)):
                    for key, count in bag.items():
                        kinds[index][key[1]] += count
                out.append("DRC: only before %s, only after %s" % (dict(kinds[0]), dict(kinds[1])))
                out += ["    was %s" % (key,) for key in list(gone)[:SHOWN]] + ["    is %s" % (key,) for key in list(new)[:SHOWN]]
            out.append("(%d DRC findings)" % sum(a.values()))
    return out, found.notes + notes


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", type=int, default=0, help="KiCad 9 or 10; default: 9, and 10 for a newer board")
    parser.add_argument("--no-drc", action="store_true")
    parser.add_argument("boards", nargs="+")
    parser.add_argument("--show", type=int, default=3, help="so many findings of each side")
    args = parser.parse_args(argv)
    global SHOWN
    SHOWN = args.show
    bad = 0
    for path in args.boards:
        start = time.time()
        try:
            with open(path, encoding="utf-8") as file:
                head = re.search(r"\(version \"?(\d+)", file.read(400))
            version = args.version or (10 if head and int(head.group(1)) > mod.VERSION else 9)
            found, notes = compare(path, version, not args.no_drc)
        except (mod.BoardFileError, sexpr.SexprError, kicad.KiCadError) as error:
            found, notes, version = ["%s: %s" % (type(error).__name__, error)], [], 0
        wrong = [x for x in found if not x.startswith("(")]
        bad += bool(wrong)
        print("%s [KiCad %d, %.0f s]: %s %s" % (path, version, time.time() - start, "DIFFERENT" if wrong else "the same", " ".join(x for x in found if x.startswith("("))), notes or "", flush=True)
        for one in wrong:
            print("    " + one[:900], flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
