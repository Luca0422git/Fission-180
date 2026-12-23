"""What KiCad says about every design of the corpus, kept in the cache for later comparisons.

    python3 tools/fission180/ecad/baseline.py --show          (what is known: asks KiCad nothing)
    python3 tools/fission180/ecad/baseline.py [--kicad 9] [name ...]        (asks what is missing)

The counts of the last full round are in baseline.json beside this file, for whoever has no
cache: there is no need to run the whole corpus again to know them.

    import baseline
    kept = baseline.load("cynthion")          (made when it is not there; version=9 or 10)
    kept.erc, kept.drc, kept.netlist, kept.pos    as kicad_run's functions give them
    kept.gerbers, kept.drill                      lists of paths
    kept.problems                                 {what: why KiCad did not do it}

All of it is about the design as it was published, not about the copy in KiCad 10's format.
Compare like with like: the ERC and DRC of KiCad depend on the rules in the design's own
.kicad_pro and .kicad_dru files.
"""

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import corpus  # noqa: E402
import kicad_run  # noqa: E402

KNOWN = Path(__file__).with_name("baseline.json")


class Baseline:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.summary = self._read("summary")
        self.problems = self.summary["problems"]
        self.erc = self._read("erc")
        self.drc = self._read("drc")
        self.netlist = self._read("netlist")
        self.pos = self._read("pos")
        self.gerbers = sorted((self.folder / "gerbers").glob("*"))
        self.drill = sorted((self.folder / "drill").glob("*"))

    def _read(self, name):
        path = self.folder / (name + ".json")
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _place(design, version):
    return design.folder / ("baseline-kicad%d" % version)


def make(design, version=kicad_run.DEFAULT):
    """Asks KiCad everything about one design."""
    folder = _place(design, version)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    board, schematic, root = design.board, design.schematic, design.root
    problems, seconds = {}, {}

    def ask(name, function, *args, **options):
        start = time.monotonic()
        try:
            answer = function(*args, version=version, root=root, **options)
        except kicad_run.KiCadError as error:
            problems[name] = str(error)
            answer = None
        seconds[name] = round(time.monotonic() - start, 1)
        if answer is not None and name not in ("gerbers", "drill"):
            text = json.dumps(answer, indent=1, ensure_ascii=False)
            (folder / (name + ".json")).write_text(text, encoding="utf-8")
        return answer

    drc = ask("drc", kicad_run.drc, board)
    pos = ask("pos", kicad_run.pos, board)
    gerbers = ask("gerbers", kicad_run.gerbers, board, folder / "gerbers")
    drill = ask("drill", kicad_run.drill, board, folder / "drill")
    erc = netlist = None
    if schematic is None:
        problems["erc"] = problems["netlist"] = "no schematic"
    elif schematic.suffix == ".sch":
        problems["erc"] = problems["netlist"] = "kicad-cli loses the symbols of KiCad 5's .sch"
    else:
        erc = ask("erc", kicad_run.erc, schematic)
        netlist = ask("netlist", kicad_run.netlist, schematic)
    summary = {
        "kicad": version,
        "erc": kicad_run.count(erc) if erc is not None else None,
        "drc": kicad_run.count(drc["findings"]) if drc else None,
        "unconnected": len(drc["unconnected"]) if drc else None,
        "parts": len(netlist["parts"]) if netlist else None,
        "nets": len(netlist["nets"]) if netlist else None,
        "placed": len(pos) if pos is not None else None,
        "gerbers": len(gerbers or ()),
        "drill": len(drill or ()),
        "problems": problems,
        "seconds": seconds,
    }
    # Written last: a folder with it is complete.
    (folder / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return Baseline(folder)


def load(design, version=kicad_run.DEFAULT, again=False):
    if isinstance(design, str):
        design = corpus.design(design)
    folder = _place(design, version)
    if again or not (folder / "summary.json").exists():
        return make(design, version)
    return Baseline(folder)


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--kicad", type=int, choices=(9, 10), default=kicad_run.DEFAULT)
    parser.add_argument("--again", action="store_true", help="ask KiCad again")
    parser.add_argument("--show", action="store_true", help="only show what is known")
    options = parser.parse_args(argv)
    kicad = str(options.kicad)
    known = json.loads(KNOWN.read_text(encoding="utf-8")) if KNOWN.exists() else {}
    print("%-23s %5s %6s %6s %6s %5s" % ("design", "ERC", "DRC", "unconn", "nets", "parts"))
    if options.show:
        for name, s in known.get(kicad, {}).items():
            if not options.names or name in options.names:
                _show(name, s)
        return 0
    designs = corpus.designs(options.names)
    answers = kicad_run.map_files(lambda d: load(d, options.kicad, options.again), designs)
    for design, kept in answers:
        s = {k: v for k, v in kept.summary.items() if k not in ("seconds", "kicad")}
        known.setdefault(kicad, {})[design.id] = s
        _show(design.id, s)
    KNOWN.write_text(json.dumps(known, indent=1) + "\n", encoding="utf-8")
    return 0


def _show(name, s):
    shown = [sum(s[k].values()) if s[k] is not None else "-" for k in ("erc", "drc")]
    shown += [s[k] if s[k] is not None else "-" for k in ("unconnected", "nets", "placed")]
    why = "; ".join("%s: %s" % (k, v.splitlines()[-1]) for k, v in s["problems"].items())
    print("%-23s %5s %6s %6s %6s %5s  %s" % (name, *shown, why))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
