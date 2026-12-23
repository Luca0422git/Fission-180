"""Real open-source KiCad designs that Fission 180's electronics is tried on.

    python3 tools/fission180/ecad/corpus.py list                 (the table)
    python3 tools/fission180/ecad/corpus.py fetch [name ...]      (all that are not "huge")
    python3 tools/fission180/ecad/corpus.py measure               (counts again, into corpus.json)

    import corpus
    for design in corpus.designs():                               (fetches what is missing)
        design.board, design.schematic, design.root               (paths, as published)
        design.new_board, design.new_schematic, design.new_root    (in KiCad 10's own format)

corpus.json names each design's repository, commit and license, read from its license file.
The files are fetched into the ignored cache folder at that commit and are NEVER put into our
repository: they are other people's work under their own licenses, and only read by our
checks. Only KiCad's own text files and the license are fetched. Nothing in them is ever run.

They lie in the main checkout's .fission180-cache/ecad/corpus, one copy for all worktrees
(FISSION180_ECAD_CORPUS: another folder).
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kicad_run  # noqa: E402

LIST = Path(__file__).with_name("corpus.json")
#: The first format number of each KiCad's boards, newest first.
VERSIONS = (
    (20250000, 10),
    (20240200, 9),
    (20230000, 8),
    (20211100, 7),
    (20190000, 6),
    (20171100, 5),
    (0, 4),
)
WANTED = (
    "*.kicad_pcb *.kicad_sch *.kicad_sym *.kicad_mod *.kicad_pro *.kicad_dru *.kicad_wks "
    "*.sch *.lib *.dcm *.pro *.mod fp-lib-table sym-lib-table"
).split()


def home():
    return Path(os.environ.get("FISSION180_ECAD_CORPUS") or kicad_run.CACHE / "ecad" / "corpus")


class Design:
    """One design of corpus.json; its fields are attributes, its files paths."""

    def __init__(self, entry):
        self.entry = entry
        self.id = entry["id"]
        self.folder = home() / self.id
        self.root = self.folder / "as-published"
        self.new_root = self.folder / "kicad10"
        self.board = self.root / entry["board"]
        self.new_board = self.new_root / entry["board"]
        self.schematic = self.root / entry["schematic"] if entry["schematic"] else None

    @property
    def new_schematic(self):
        """The schematic in KiCad 10's format, or None where kicad-cli 10 cannot make one.

        It reads KiCad 5's .sch without the symbols (no parts, no nets). And its "upgrade"
        harms some newer ones: every unit of a KiCad 6 symbol becomes unit 1, bus aliases
        are lost. So a copy counts only when it still gives the same nets as the original.
        """
        name = self.entry["schematic"]
        said = json.loads((self.folder / "done.json").read_text())["upgrade"]
        return self.new_root / name if name and name not in said else None

    def __repr__(self):
        return "<Design %s>" % self.id

    def ready(self):
        try:
            done = json.loads((self.folder / "done.json").read_text())
        except (OSError, ValueError):
            return False
        return done.get("commit") == self.entry.get("commit")

    # --- fetching ---

    def fetch(self):
        if self.ready():
            return self
        shutil.rmtree(self.folder, ignore_errors=True)
        self.root.mkdir(parents=True)
        if "demo" in self.entry:
            self._from_kicad()
        else:
            self._from_git()
        if not self.board.is_file():
            raise RuntimeError("%s: %s is not there" % (self.id, self.entry["board"]))
        said = self._upgrade()
        done = {"commit": self.entry.get("commit"), "upgrade": said}
        (self.folder / "done.json").write_text(json.dumps(done, indent=1))
        return self

    def _from_kicad(self):
        """KiCad's demos come with its image."""
        demos = kicad_run.where(self.entry["demo"]) / "usr/share/kicad/demos"
        name = self.entry["board"].split("/")[0]
        kept = shutil.ignore_patterns("*.step", "*.stp", "*.wrl", "*.pdf", "*.png", "*.jpg")
        shutil.copytree(demos / name, self.root / name, ignore=kept)

    def _from_git(self):
        def git(*args):
            subprocess.run(
                ["git", "-C", str(self.root), *args],
                check=True,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1"),
            )

        git("init", "-q")
        git("remote", "add", "origin", self.entry["repo"])
        git("config", "core.symlinks", "false")
        git("config", "core.hooksPath", "/dev/null")
        patterns = ["/" + name for name in self.entry["license_files"]]
        for folder in self.entry["folders"]:
            place = "/" if folder == "." else "/%s/**/" % folder
            patterns += [place + ("**/" if folder == "." else "") + kind for kind in WANTED]
        git("sparse-checkout", "set", "--no-cone", *patterns)
        git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", self.entry["commit"])
        git("checkout", "-q", "FETCH_HEAD")
        shutil.rmtree(self.root / ".git")

    def _upgrade(self):
        """A second copy that KiCad 10 has read and written again; {file: what it said}."""
        said = {}
        shutil.copytree(self.root, self.new_root)
        for path in [self.board, *self.sheets()]:
            if path.suffix == ".sch":
                said[self.entry["schematic"]] = "kicad-cli cannot upgrade a KiCad 5 schematic"
                break
            folder = self.new_root / path.relative_to(self.root).parent
            answer = kicad_run.upgrade_project(folder, folder, [path.name])
            if answer[path.name]:
                said[str(path.relative_to(self.root))] = answer[path.name]
        name = self.entry["schematic"]
        if name and name not in said:
            old, new = (kicad_run.netlist(r / name) for r in (self.root, self.new_root))
            changed = kicad_run.net_difference(old, new)
            if changed["parts"] or changed["nets"]:
                said[name] = "the upgrade changed the design (%d nets): not used" % len(
                    changed["nets"]
                )
        return said

    # --- what is in it ---

    def sheets(self, new=False):
        """The files of the schematic: the first sheet and every sheet it leads to."""
        first = self.new_schematic if new else self.schematic
        if not first or not first.is_file():
            return []
        found, todo = [], [first]
        while todo:
            path = todo.pop(0)
            if path in found or not path.is_file():
                continue
            found.append(path)
            text = path.read_text(encoding="utf-8", errors="replace")
            names = re.findall(r'\(property "Sheet ?file" "([^"]+)"', text)
            names += re.findall(r'^F1 "([^"]+\.sch)"', text, re.M)
            todo += [path.parent / name for name in names]
        return found

    def measure(self):
        text = self.board.read_text(encoding="utf-8", errors="replace")

        def count(pattern):
            return len(re.findall(pattern, text))

        number = re.search(r"\(version (\d+)", text)
        number = int(number[1]) if number else 0
        nets = set(re.findall(r'\(net (?:\d+ )?"?([^")]+)"?\)', text))
        twins = (("+", "-"), ("_P", "_N"), ("_p", "_n"), ("DP", "DM"), ("D_P", "D_N"))
        pairs = {
            net[: -len(plus)]
            for net in nets
            for plus, minus in twins
            if net.endswith(plus) and net[: -len(plus)] + minus in nets
        }
        parts = re.split(r"\n\s*\((?:module|footprint) ", text)[1:]
        layers = re.search(r"\(layers\b(.*?)\n\s*\)\s*\n", text, re.S)
        # KiCad 4 to 6 let people name copper layers as they like; the kind tells them apart.
        copper = len(
            re.findall(r'\(\d+ (?:"[^"]*"|\S+) (?:signal|power|mixed|jumper)\b', layers[1])
        )
        return {
            "kicad": next(kicad for least, kicad in VERSIONS if number >= least),
            "format": number,
            "layers": copper,
            "parts": len(parts),
            "back": sum(bool(re.search(r'\(layer "?B\.Cu', p[:900])) for p in parts),
            "tracks": count(r"\(segment\b"),
            "arcs": count(r"\n\s*\(arc\s"),
            "vias": count(r"\(via\b"),
            "zones": count(r"\n\s*\(zone\b"),
            "pairs": len(pairs),
            "custom": count(r"\(pad\s+\S+\s+\w+\s+custom\b"),
            "sheets": len(self.sheets()),
            "kB": len(text) // 1000,
        }


def entries():
    return json.loads(LIST.read_text(encoding="utf-8"))


def design(name):
    """One design by its name, fetched."""
    for entry in entries():
        if entry["id"] == name:
            return Design(entry).fetch()
    raise KeyError(name)


def designs(names=(), fetch=True):
    """The designs, fetched when they are not there; without names all but the huge ones."""
    found = [
        Design(entry)
        for entry in entries()
        if (entry["id"] in names if names else not entry.get("huge"))
    ]
    missing = set(names) - {one.id for one in found}
    if missing:
        raise KeyError(", ".join(sorted(missing)))
    if fetch:
        for one in found:
            one.fetch()
    return found


def table():
    columns = "kicad layers parts back tracks arcs vias zones pairs custom sheets kB".split()
    lines = ["%-23s" % "design" + "".join("%7s" % c for c in columns) + "  license"]
    for entry in entries():
        counts = entry.get("counts", {})
        line = "%-23s" % entry["id"] + "".join("%7s" % counts.get(c, "?") for c in columns)
        lines.append(line + "  " + entry["license"])
    return "\n".join(lines)


def main(argv):
    command = argv[0] if argv else "list"
    if command == "list":
        print(table())
    elif command == "fetch":
        for one in designs(argv[1:], fetch=False):
            one.fetch()
            said = json.loads((one.folder / "done.json").read_text())["upgrade"]
            print("%s: %s" % (one.id, one.board))
            for name, text in said.items():
                print("    in KiCad 10's format: %s: %s" % (name, text.splitlines()[-1]))
    elif command == "measure":
        listed = entries()
        for entry in listed:
            entry["counts"] = Design(entry).fetch().measure()
        LIST.write_text(json.dumps(listed, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(table())
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
