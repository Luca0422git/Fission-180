"""Runs kicad-cli (the unpacked KiCad of get_kicad.sh) and gives its answers as Python data.

    import kicad_run as kicad
    kicad.drc("board.kicad_pcb")["findings"]        # KiCad 10; version=9 for KiCad 9
    kicad.gerbers("board.kicad_pcb", "out/")

    python3 tools/fission180/ecad/kicad_run.py 10 sch erc my.kicad_sch    (any kicad-cli call)
    python3 tools/fission180/ecad/kicad_run.py --opens my.kicad_pcb       (does KiCad open it?)

KiCad runs in a small box of its own (Linux namespaces: `unshare` + `chroot`): it sees its own
folder, the design's folder read-only, an empty home folder and an output folder, and no
network. So the files may lie anywhere, KiCad cannot change them, and nothing stays mounted
afterwards. Works as root, and as a normal user where user namespaces are allowed.

At most two run at once here (`map_files`), and each waits for one of the machine's places
(slot.sh), because helpers work side by side.

An answer is kept (.fission180-cache/ecad/answers) under the KiCad version, the command and the
contents of the design's files: the same question is asked once, by whichever worktree. The
folder can be deleted at any time; FISSION180_KICAD_CACHE=0 asks KiCad again.

KiCad is GPL and stays a separate program; this module only starts it and reads the files it
writes.
"""

import collections
import concurrent.futures
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _main_checkout():
    """The checkout that all worktrees belong to: they share its (ignored) cache folder."""
    try:
        done = subprocess.run(
            ["git", "-C", str(REPO), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return REPO
    folder = Path(done.stdout.strip())
    return folder.parent if folder.name == ".git" else REPO


MAIN = _main_checkout()
CACHE = MAIN / ".fission180-cache"
ANSWERS = CACHE / "ecad" / "answers"
DEFAULT = 10
AT_ONCE = 2
_slots = threading.BoundedSemaphore(AT_ONCE)

#: What kicad-cli's exit codes mean.
CODES = {1: "arguments", 2: "unknown", 3: "input file", 4: "output file", 5: "rules violated"}
CODES[124] = "stopped, too slow"

#: code: exit code; text: everything it printed; files: {name: bytes}.
Result = collections.namedtuple("Result", "code text files")


class KiCadError(RuntimeError):
    """kicad-cli did not do it; the message has what it said."""


_KINDS = {
    ".kicad_pcb": "pcb",
    ".kicad_sch": "sch",
    ".sch": "sch",
    ".kicad_sym": "sym",
    ".lib": "sym",
    ".pretty": "fp",
}


# --- finding the unpacked KiCad ----------------------------------------------------------------


def _major(root):
    """The major version of an unpacked KiCad, or None when the folder is not one."""
    if not (root / "usr/bin/kicad-cli").exists():
        return None
    for name in (root / "home/kicad/.config/kicad").glob("*.*"):
        return int(name.name.split(".")[0])
    return None


def _usable(root):
    """Unpackers that turn links into text files leave a KiCad that cannot start."""
    loader = root / "usr/lib64/ld-linux-x86-64.so.2"
    return loader.is_symlink() or (loader.exists() and loader.stat().st_size > 1000)


def where(version=DEFAULT):
    """The folder of the unpacked KiCad: FISSION180_KICAD_DIR first, then our cache."""
    version = int(str(version).split(".")[0])
    places = []
    given = os.environ.get("FISSION180_KICAD_DIR")
    if given:
        places += [Path(given)] + sorted(p for p in Path(given).glob("*") if p.is_dir())
    if (CACHE / "kicad").is_dir():
        places += sorted((CACHE / "kicad").iterdir(), reverse=True)
    broken = None
    for root in places:
        if _major(root) == version:
            if _usable(root):
                return root.resolve()
            broken = root
    if broken:
        raise KiCadError("%s was unpacked without its links: unpack it again" % broken)
    raise KiCadError(
        "KiCad %d is not there: tools/fission180/ecad/get_kicad.sh %d" % (version, version)
    )


def available(version=DEFAULT):
    try:
        where(version)
    except KiCadError:
        return False
    return True


# --- kept answers ------------------------------------------------------------------------------

#: What KiCad looks at besides the file it is given.
_LOOKED_AT = (
    ".kicad_pcb .kicad_sch .kicad_sym .kicad_mod .kicad_pro .kicad_dru .kicad_wks .sch .lib "
    ".dcm .pro .mod"
).split()
#: A folder with more than this in it is not looked through, and nothing is kept.
_TOO_MANY = 20_000
#: So many answers are kept; then the oldest quarter goes.
_MOST = 4_000


def _key(kicad, program, args, source, libraries):
    """The name an answer is kept under, or None when it should not be."""
    if os.environ.get("FISSION180_KICAD_CACHE") == "0":
        return None
    about = kicad / "fission180-image.json"
    image = about.read_text(encoding="utf-8") if about.exists() else str(kicad)
    total = hashlib.sha256(repr(("1", image, program, args, bool(libraries))).encode())
    # A board's answer does not depend on other boards, a schematic's not on boards.
    asked = {word.split("/")[-1] for word in args}
    boards = args[:1] == ["pcb"] and "--schematic-parity" not in args
    skipped = (".kicad_pcb", ".kicad_sch", ".sch") if boards else (".kicad_pcb",)
    seen = 0
    for folder, folders, names in os.walk(source):
        folders.sort()
        seen += len(names) + len(folders)
        if seen > _TOO_MANY:
            return None
        for name in sorted(names):
            ending = os.path.splitext(name)[1]
            if ending not in _LOOKED_AT and name not in ("fp-lib-table", "sym-lib-table") and name not in asked:
                continue
            if ending in skipped and name not in asked:
                continue
            path = os.path.join(folder, name)
            try:
                with open(path, "rb") as file:
                    data = hashlib.file_digest(file, "sha256").hexdigest()
            except OSError:
                continue
            total.update(("%s %s\n" % (os.path.relpath(path, source), data)).encode())
    return total.hexdigest()[:40]


def _kept(key):
    folder = ANSWERS / key
    try:
        about = json.loads((folder / "answer.json").read_text(encoding="utf-8"))
        files = {name: (folder / "out" / name).read_bytes() for name in about["files"]}
    except (OSError, ValueError, KeyError):
        return None
    return Result(about["code"], about["text"], files)


def _keep(key, result):
    """Written beside and renamed: another run never sees half an answer."""
    ANSWERS.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="new-", dir=ANSWERS))
    try:
        for name, data in result.files.items():
            goal = folder / "out" / name
            goal.parent.mkdir(parents=True, exist_ok=True)
            goal.write_bytes(data)
        about = {"code": result.code, "text": result.text, "files": list(result.files)}
        (folder / "answer.json").write_text(json.dumps(about, indent=1), encoding="utf-8")
        folder.rename(ANSWERS / key)
        kept = [(path.stat().st_mtime, path) for path in ANSWERS.iterdir()]
        if len(kept) > _MOST:
            for _, old in sorted(kept)[: _MOST // 4]:
                shutil.rmtree(old, ignore_errors=True)
    except OSError:  # somebody was faster, or the disk is full: only the keeping is lost
        shutil.rmtree(folder, ignore_errors=True)


def _in_line():
    """slot.sh, which waits for one of the machine's places; it runs at low priority."""
    for repo in (REPO, MAIN):
        script = repo / "tools/fission180/ecad/slot.sh"
        if script.exists():
            return [str(script)]
    return ["nice", "-n", "10"]


# --- one run -----------------------------------------------------------------------------------

_BOX = """
set -e
mount --bind "$BOX" "$ROOT/mnt"
mount --bind "$SOURCE" "$ROOT/mnt/in"
mount -o remount,bind,ro "$ROOT/mnt/in"
mount --rbind /dev "$ROOT/dev"
mount -t proc proc "$ROOT/proc"
exec chroot "$ROOT" /usr/bin/env -i HOME=/mnt/home PATH=/usr/bin:/bin LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 TMPDIR=/mnt/tmp sh -c 'cd /mnt/out && exec "$@"' sh "$@"
"""


def run(
    version,
    args,
    root=None,
    outdir=None,
    timeout=240,
    copied_in=(),
    libraries=False,
    program="kicad-cli",
):
    """Runs `kicad-cli <args>`.

    args    strings as they are; a pathlib.Path is a design file (it becomes its place in the
            box); "OUT" or "OUT/name" is the output folder or a file in it
    root    the folder the design may read (its libraries, sub-sheets); default: the file's own
    outdir  a folder the output is written to as well; it is in Result.files anyway
    copied_in  files, or folders (what is in them), put into the output folder first: for the
            calls of kicad-cli that change a file where it lies
    libraries  with KiCad's own libraries set up, as on a real KiCad. Only the checks look at
            them ("the symbol is not the one in the library"), and KiCad 10 reads all of
            them first: 5 seconds instead of half of one
    """
    kicad = where(version)
    paths = [Path(a).resolve() for a in args if isinstance(a, Path)]
    if root is None and paths:
        root = paths[0] if paths[0].is_dir() else paths[0].parent
    source = Path(root).resolve() if root else None
    line = []
    for one in args:
        if isinstance(one, Path):
            line.append("/mnt/in/" + str(one.resolve().relative_to(source)))
        elif isinstance(one, str) and (one == "OUT" or one.startswith("OUT/")):
            line.append("/mnt/out" + one[3:])
        else:
            line.append(str(one))
    key = None
    if source and not copied_in:
        key = _key(kicad, program, line, source, libraries)
    result = _kept(key) if key else None
    if result is None:
        with _slots:
            result = _ask(kicad, program, line, source, copied_in, libraries, timeout)
        # 0 done, 3 a file KiCad cannot read, 5 rules violated: it would say the same again.
        if key and result.code in (0, 3, 5):
            _keep(key, result)
    if outdir is not None:
        for name, data in result.files.items():
            goal = Path(outdir) / name
            goal.parent.mkdir(parents=True, exist_ok=True)
            goal.write_bytes(data)
    return result


def _ask(kicad, program, line, source, copied_in, libraries, timeout):
    with tempfile.TemporaryDirectory(prefix="fission180-kicad-") as box:
        box = Path(box)
        for name in ("in", "home", "tmp", "out"):
            (box / name).mkdir()
        if libraries:
            shutil.copytree(kicad / "home/kicad/.config", box / "home/.config")
        for path in copied_in:
            if Path(path).is_dir():
                shutil.copytree(path, box / "out", dirs_exist_ok=True)
            else:
                shutil.copy(path, box / "out")
        # The time counts from when it has its place, not while it waits for one.
        turn = ["nice", "-n", "10"] if line == ["version"] else _in_line()
        command = [*turn, "timeout", str(timeout), "unshare", "--mount", "--net"]
        if os.getuid() != 0:
            command.append("--map-root-user")
        command += ["sh", "-c", _BOX, "sh", program] + line
        environment = dict(
            os.environ, BOX=str(box), ROOT=str(kicad), SOURCE=str(source or box / "in")
        )
        done = subprocess.run(
            command,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        text = done.stdout.decode("utf-8", "replace")
        if done.returncode == 124:
            text += "\nstopped after %s seconds" % timeout
        files = {
            str(path.relative_to(box / "out")): path.read_bytes()
            for path in sorted((box / "out").rglob("*"))
            if path.is_file()
        }
    return Result(done.returncode, re.sub(r"\x1b\[[\d;]*m", "", text).strip(), files)


def _must(result, *wanted):
    if result.code not in (0, 5) or any(name not in result.files for name in wanted):
        raise KiCadError(
            "kicad-cli: exit code %d (%s): %s"
            % (result.code, CODES.get(result.code, "?"), result.text[-600:])
        )
    return result


def map_files(function, files):
    """[(file, answer or the KiCadError)] with two at a time, in the order of `files`."""

    def one(path):
        try:
            return path, function(path)
        except KiCadError as error:
            return path, error

    with concurrent.futures.ThreadPoolExecutor(AT_ONCE) as pool:
        return list(pool.map(one, files))


# --- checks ------------------------------------------------------------------------------------


def _finding(raw, sheet=None, scale=1):
    items = []
    for item in raw.get("items", ()):
        spot = item.get("pos") or {}
        items.append(
            {
                "text": item.get("description", ""),
                "uuid": item.get("uuid", ""),
                "x": round(spot["x"] * scale, 6) if spot else None,
                "y": round(spot["y"] * scale, 6) if spot else None,
            }
        )
    finding = {
        "type": raw["type"],
        "severity": raw["severity"],
        "text": raw["description"],
        "excluded": bool(raw.get("excluded")),
        "items": items,
    }
    if sheet is not None:
        finding["sheet"] = sheet
    return finding


def erc(schematic, version=DEFAULT, root=None, libraries=True):
    """KiCad's ERC: a list of findings (type, severity, text, excluded, sheet, items), mm.

    libraries=False: 10 times faster with KiCad 10, but every part then has a finding
    lib_symbol_issues / footprint_link_issues, because KiCad does not know its libraries.
    """
    result = _must(
        run(
            version,
            ["sch", "erc", "--format", "json", "--severity-all", "-o", "OUT/erc.json"]
            + [Path(schematic)],
            root,
            libraries=libraries,
        ),
        "erc.json",
    )
    report = json.loads(result.files["erc.json"])
    # KiCad 9 writes the places in an ERC report 100 times too small (31.75 mm as 0.3175).
    scale = 100 if report["kicad_version"].startswith("9.") else 1
    return [
        _finding(raw, sheet["path"], scale)
        for sheet in report["sheets"]
        for raw in sheet["violations"]
    ]


def drc(
    board,
    version=DEFAULT,
    root=None,
    parity=False,
    refill=False,
    all_track_errors=True,
    libraries=True,
    timeout=240,
):
    """KiCad's DRC: {"findings": [...], "unconnected": [...], "parity": [...]}, mm.

    all_track_errors  every finding of a track, not only its first (KiCad's default)
    parity            compare with the schematic of the same name too
    refill            fill the zones again first
    libraries         False: faster, but see erc()
    timeout           seconds; KiCadError when it takes longer (some boards make KiCad hang)
    """
    args = ["pcb", "drc", "--format", "json", "--severity-all", "-o", "OUT/drc.json"]
    if all_track_errors:
        args.append("--all-track-errors")
    if parity:
        args.append("--schematic-parity")
    if refill:
        args.append("--refill-zones")
    result = _must(run(version, args + [Path(board)], root, libraries=libraries, timeout=timeout), "drc.json")
    report = json.loads(result.files["drc.json"])
    return {
        "findings": [_finding(raw) for raw in report["violations"]],
        "unconnected": [_finding(raw) for raw in report["unconnected_items"]],
        "parity": [_finding(raw) for raw in report.get("schematic_parity", ())],
    }


def count(findings):
    """{type: how many}, for comparing two lists of findings at a glance."""
    return dict(sorted(collections.Counter(f["type"] for f in findings).items()))


def opens(path, version=DEFAULT, root=None):
    """Does KiCad open this file? "" for yes, else what it said.

    .kicad_sch, .kicad_pcb, .kicad_sym, .kicad_mod, or a .pretty folder.
    """
    path = Path(path)
    if path.suffix == ".kicad_mod":
        with tempfile.TemporaryDirectory(prefix="fission180-fp-") as folder:
            library = Path(folder) / "one.pretty"
            library.mkdir()
            shutil.copy(path, library)
            return opens(library, version)
    if path.suffix == ".kicad_sch":
        args, wanted = ["sch", "export", "netlist", "-o", "OUT/x.net", path], "x.net"
    elif path.suffix == ".kicad_pcb":
        args, wanted = ["pcb", "export", "pos", "-o", "OUT/x.pos", path], "x.pos"
    elif path.suffix == ".kicad_sym":
        args, wanted = ["sym", "upgrade", "--force", "-o", "OUT/x.kicad_sym", path], None
    elif path.suffix == ".pretty":
        args, wanted = ["fp", "upgrade", "--force", "-o", "OUT/x.pretty", path], None
    else:
        return "not a KiCad file: %s" % path.name
    result = run(version, args, root)
    if result.code == 0 and result.files and (wanted is None or wanted in result.files):
        return ""
    return result.text[-1000:] or "exit code %d" % result.code


# --- exports -----------------------------------------------------------------------------------


def _parse(text):
    """KiCad's bracket files as nested lists of strings (enough for a netlist)."""
    stack = [[]]
    for quoted, bracket, word in re.findall(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)', text, re.S):
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            done = stack.pop()
            stack[-1].append(done)
        else:
            stack[-1].append(word or re.sub(r"\\(.)", r"\1", quoted))
    return stack[0][0]


def _child(node, name):
    return next((n for n in node if isinstance(n, list) and n[0] == name), [])


def _value(node, name):
    found = _child(node, name)
    return found[1] if len(found) > 1 else ""


def netlist(schematic, version=DEFAULT, root=None):
    """{"parts": {ref: {value, footprint}}, "nets": {name: [(ref, pin), ...]}}, sorted."""
    result = _must(
        run(version, ["sch", "export", "netlist", "-o", "OUT/x.net", Path(schematic)], root),
        "x.net",
    )
    tree = _parse(result.files["x.net"].decode("utf-8"))
    parts = {
        _value(comp, "ref"): {
            "value": _value(comp, "value"),
            "footprint": _value(comp, "footprint"),
        }
        for comp in _child(tree, "components")[1:]
    }
    nets = {}
    for net in _child(tree, "nets")[1:]:
        nodes = [n for n in net if isinstance(n, list) and n[0] == "node"]
        nets[_value(net, "name")] = sorted((_value(n, "ref"), _value(n, "pin")) for n in nodes)
    return {"parts": dict(sorted(parts.items())), "nets": dict(sorted(nets.items()))}


def net_difference(ours, theirs):
    """What differs between two netlist() answers, whatever the nets are called.

    {"parts": refs that only one has or that differ, "nets": sets of pins only one has,
     "names": {ours: theirs} of nets with the same pins and another name}
    """
    parts = sorted(
        ref
        for ref in set(ours["parts"]) | set(theirs["parts"])
        if ours["parts"].get(ref) != theirs["parts"].get(ref)
    )
    mine = {tuple(map(tuple, pins)): name for name, pins in ours["nets"].items()}
    other = {tuple(map(tuple, pins)): name for name, pins in theirs["nets"].items()}
    names = {mine[p]: other[p] for p in mine if p in other and mine[p] != other[p]}
    only = [("ours", mine[p], p) for p in mine if p not in other]
    only += [("theirs", other[p], p) for p in other if p not in mine]
    return {"parts": parts, "nets": sorted(only), "names": names}


def gerbers(board, outdir, version=DEFAULT, layers=None, root=None, args=()):
    """Plots the layers (all by default) as Gerber X2 into outdir; the paths of the files."""
    line = ["pcb", "export", "gerbers", "-o", "OUT", *args]
    if layers:
        line += ["--layers", layers if isinstance(layers, str) else ",".join(layers)]
    result = _must(run(version, line + [Path(board)], root, outdir))
    return [Path(outdir) / name for name in result.files]


def drill(board, outdir, version=DEFAULT, separate=True, root=None, args=()):
    """Excellon drill files in mm (plated and unplated apart); the paths of the files."""
    line = ["pcb", "export", "drill", "-o", "OUT/", *args]
    if separate:
        line.append("--excellon-separate-th")
    result = _must(run(version, line + [Path(board)], root, outdir))
    return [Path(outdir) / name for name in result.files]


def pos(board, version=DEFAULT, root=None, args=()):
    """The pick-and-place file as a list of dicts (Ref, Val, Package, PosX, PosY, Rot, Side)."""
    line = ["pcb", "export", "pos", "--format", "csv", "--units", "mm", "-o", "OUT/x.csv", *args]
    result = _must(run(version, line + [Path(board)], root), "x.csv")
    return list(csv.DictReader(io.StringIO(result.files["x.csv"].decode("utf-8"))))


def bom(schematic, version=DEFAULT, root=None, fields=None, group=("Value", "Footprint")):
    """The parts list as a list of dicts."""
    fields = fields or ("Reference", "Value", "Footprint", "${QUANTITY}", "${DNP}")
    line = ["sch", "export", "bom", "--fields", ",".join(fields), "--labels", ",".join(fields)]
    line += ["--group-by", ",".join(group), "--ref-range-delimiter", "", "-o", "OUT/x.csv"]
    result = _must(run(version, line + [Path(schematic)], root), "x.csv")
    return list(csv.DictReader(io.StringIO(result.files["x.csv"].decode("utf-8"))))


def picture(design, outdir, kind="svg", version=DEFAULT, layers=None, root=None, args=()):
    """A schematic (one file a sheet) or board as "svg" or "pdf"; the paths of the files."""
    design = Path(design)
    if design.suffix == ".kicad_sch":
        goal = "OUT" if kind == "svg" else "OUT/%s.pdf" % design.stem
        line = ["sch", "export", kind, "-o", goal, *args]
    else:
        layers = layers or "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,Edge.Cuts"
        layers = layers if isinstance(layers, str) else ",".join(layers)
        line = ["pcb", "export", kind, "--layers", layers, *args]
        line += ["--mode-single"] if not args else []
        line += ["-o", "OUT/%s.%s" % (design.stem, kind)]
    result = _must(run(version, line + [design], root, outdir))
    return [Path(outdir) / name for name in result.files]


#: kicad-cli 9 cannot upgrade a board; KiCad 9's own Python can (run inside the box).
_RESAVE = "import sys, pcbnew; pcbnew.SaveBoard(sys.argv[1], pcbnew.LoadBoard(sys.argv[1]))"


def _upgrade_line(version, name, force=True):
    """What run() needs to bring the board or schematic OUT/name up to date."""
    kind = _KINDS[Path(name).suffix]
    if int(str(version).split(".")[0]) >= 10:
        args = [kind, "upgrade"] + (["--force"] if force else []) + ["OUT/" + name]
        return {"args": args}
    if kind == "sch":
        raise KiCadError("kicad-cli 9 cannot upgrade a schematic, only KiCad 10's can")
    return {"args": ["-I", "-c", _RESAVE, "OUT/" + name], "program": "python3"}


def upgrade(source, target, version=DEFAULT, force=True):
    """Writes `source` to `target` in KiCad `version`'s own format, by KiCad itself.

    KiCad 9 does boards, symbols and footprints, KiCad 10 schematics too.

    force=False leaves a file alone (it is only copied) when it is in the newest format. A
    schematic keeps its sub-sheets where they are: use upgrade_project for more than one sheet.
    """
    source, target = Path(source), Path(target)
    kind = _KINDS[source.suffix]
    if kind in ("sym", "fp"):
        name = "x" + target.suffix
        args = [kind, "upgrade"] + (["--force"] if force else [])
        result = run(version, args + ["-o", "OUT/" + name, source])
    else:
        name = source.name
        result = run(version, copied_in=[source], **_upgrade_line(version, name, force))
    _must(result)
    made = {k: v for k, v in result.files.items() if k == name or k.startswith(name + "/")}
    if not made:
        raise KiCadError("kicad-cli wrote nothing: " + result.text[-600:])
    for file, data in made.items():
        goal = target / file[len(name) + 1 :] if kind == "fp" else target
        goal.parent.mkdir(parents=True, exist_ok=True)
        goal.write_bytes(data)
    return target


def upgrade_project(folder, target, boards=(), schematics=(), version=DEFAULT):
    """Copies a design's folder to `target` and lets KiCad bring the named files up to date.

    boards, schematics: names relative to `folder`; name every sheet, KiCad saves only the one
    it is given. KiCad 5's schematics (.sch) cannot be upgraded without its window. Nets can
    get another name (KiCad 7 began to name power nets after the symbol's value, not its
    pin): see net_difference. Returns {name: "" or what KiCad said}.
    """
    folder, target = Path(folder).resolve(), Path(target)
    if target.resolve() != folder:
        shutil.copytree(folder, target, dirs_exist_ok=True)
    said = {}
    for name in [*boards, *schematics]:
        line = _upgrade_line(version, name)
        result = run(version, copied_in=[target], outdir=target, **line)
        said[name] = "" if result.code == 0 else result.text[-600:]
    return said


# --- as a command ------------------------------------------------------------------------------


def main(argv):
    if argv[:1] == ["--where"]:
        print(where(argv[1] if len(argv) > 1 else DEFAULT))
        return 0
    if argv[:1] == ["--opens"]:
        bad = 0
        for name, said in map_files(opens, [Path(a) for a in argv[1:]]):
            print("%s: %s" % (name, said or "opens"))
            bad += bool(said)
        return 1 if bad else 0
    if not argv or argv[0].split(".")[0] not in ("9", "10"):
        print(__doc__)
        return 2
    # Any kicad-cli call: files that exist go in, the output comes back to the folder of -o.
    line, out = [], "."
    words = iter(argv[1:])
    for word in words:
        if word in ("-o", "--output"):
            goal = Path(next(words))
            folder = goal if goal.is_dir() or not goal.suffix else goal.parent
            out = str(folder)
            line += ["-o", "OUT/" if folder == goal else "OUT/" + goal.name]
        elif Path(word).exists() and Path(word).suffix:
            line.append(Path(word))
        else:
            line.append(word)
    result = run(argv[0], line, outdir=out, libraries="erc" in line or "drc" in line)
    print(result.text)
    return result.code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KiCadError as problem:
        sys.exit("[Fission 180] %s" % problem)
