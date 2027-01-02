# SPDX-License-Identifier: LGPL-2.1-or-later
"""From the texts of a Partdown design to the plan of its build: plain dicts and lists that a
builder (or a person) can read (docs/fission180/dev/briefs/partdown-plan.md). Pure logic, no FreeCAD.

make(files) never raises for what stands in a file: what cannot be converted is a finding with
its file, line and reason, and the part stops before that line."""

import re

from . import files, grammar, rims, sets, step_parts, units, values
from .evaluate import Entry, Reader, called_name, word_of
from .files import DRAWINGS
from .sketching import Sketch, fields
from .text import Trouble, unknown
from .values import KINDS, Quantity, num, number
from .vocabulary import (
    FEATURES,
    JOINT_OPTIONS,
    JOINTS,
    MESH_FEATURES,
    OPTION_KINDS,
    OTHER_WORDS,
    SOURCE,
)
from ..i18n import tjoin, tr, trn

FORMAT = 1
MAX_FILES = 300
MAX_WORDS = 800000  # words and numbers in all files together
MAX_PARTS = 300  # files with different values each make a part of their own
MAX_PLACED = 5000  # parts that stand in the design, every copy counted
MAX_CHAIN = 25  # files that use files that use files
# Lines without a counterpart in a Fission design: said once, kept as text.
SAYINGS = {"check", "datum", "tolerance", "pose", "physics", "fit", "arm"}
# What a part would not look different without: a line of these that cannot be read stops nothing.
LOOKS = {"material", "color", "mass", "com", "bought", "made", "or", "designation"} | SAYINGS


def make(source, main=None):
    """The plan of a design. source: what files.read() gives, or {"lid.part": its text, ...};
    main: the file that is the design, when more than one could be."""
    if isinstance(source.get("files"), dict):
        design = _Design(source["files"], source.get("steps"))
        for left in source.get("left_out", ()):
            if not left["file"].lower().endswith((".mesh", ".mesh.txt")):  # (those are never needed)
                said = tr("This file was left out: {reason}", reason=left["reason"])
                design.findings.append(finding(left["file"], 0, said, level="note"))
        return design.make(main or source.get("main"))
    return _Design(source).make(main)


def title_of(name):
    """small_feet -> Small feet"""
    said = name.replace("_", " ").strip()
    return said[:1].upper() + said[1:]


def finding(file, line, reason, text="", step=None, level="stop", mesh=False, meant=None):
    return {
        "file": file,
        "line": line,
        "text": text.strip().split("\n")[0][:200],
        "reason": reason,
        "step": step,
        "level": level,
        "mesh": mesh,
        "meant": meant,
    }


def found_by(file, trouble, statement=None, level=None, step=None):
    """The finding of a Trouble."""
    text = statement.text if statement is not None else ""
    line = trouble.line or (statement.line if statement is not None else 1)
    return finding(
        file, line, trouble.reason, text, step, level or trouble.level, trouble.mesh, trouble.meant
    )


class _Design:
    """All files of a design, the parts and assemblies that were made of them."""

    def __init__(self, texts, steps=None):
        self.steps = {row["name"]: row for row in steps or ()}  # the STEP files that came along
        self.texts = {name: text for name, text in texts.items() if not name.lower().endswith(DRAWINGS)}
        self.drawings = {name: text for name, text in texts.items() if name not in self.texts}  # (files.py: DRAWINGS)
        self.drawn = set()  # those of them that a sketch uses
        self.files, self.parts, self.assemblies = {}, [], []
        self.made, self.chain, self.findings = {}, [], []
        self.dims = {}  # (part, param): all the units in it (units.py), in files of version 3
        self.reached, self.spent = set(), [0]
        self.placed = {}  # an assembly's id: how many parts stand in it
        self.solids = {}  # of STEP files that are used part by part: the materials that each solid has (step_parts.py)

    def make(self, main):
        out = {"format": FORMAT, "main": None, "title": "", "parts": [], "assemblies": [], "findings": []}
        try:
            if len(self.texts) > MAX_FILES:
                raise Trouble(trn(
                    "This is {n} file; {most} are the most.",
                    "These are {n} files; {most} are the most.",
                    len(self.texts), most=MAX_FILES,
                ), 0, "refused")
            for name in self.texts:
                self.files[name] = grammar.parse(name, self.texts[name])
                if sum(file.size for file in self.files.values()) > MAX_WORDS:
                    raise Trouble(tr("These files have more than {count} words and numbers.", count=MAX_WORDS), 0, "refused")
            out["main"] = name = self.main_file(main)
            done = self.get(name, {}, None, 0)
            out["title"] = done["title"]
            self.roles(done)
        except Trouble as trouble:
            self.findings.append(finding(out["main"] or "", trouble.line, trouble.reason, level="refused"))
        for name, file in self.files.items():
            if file.error is not None and not any(f["file"] == name for f in self.findings):
                self.findings.append(found_by(name, file.error, level="refused"))
            elif out["main"] and name not in self.reached and file.error is None:
                self.findings.append(
                    finding(name, 1, tr("{file} does not use this file: it was not brought in.", file=out["main"]), level="note")
                )
        out["parts"], out["assemblies"], out["findings"] = self.parts, self.assemblies, self.findings
        out["drawings"] = sorted(self.drawn)
        sets.one_by_one(out, lambda thing, line, reason, level: thing["findings"].append(
            finding(line["file"], line["line"], reason, line["text"], line["id"], level)))
        sets.originals(out)
        for thing in self.parts + self.assemblies:
            self.findings += thing["findings"]
        return out

    def main_file(self, main):
        """The file that is the design: the one asked for, or the one that no other uses."""
        names = list(self.files)
        if not names:
            raise Trouble(tr("There is no Partdown file here."), 0, "refused")
        if main is not None:
            for name in (main, main + ".asm", main + ".part", re.sub(r"\.txt$", "", main)):
                if name in self.files:
                    return name
            raise Trouble(tr("There is no file {file} among these: {files}.", file=main, files=", ".join(names[:12])), 0, "refused")
        used = set()
        for name in names:
            for other in re.findall(r'"([^"\n]+\.(?:part|asm))(?:\.txt)?"', self.texts[name]):
                if self.resolve(other, name) != name:
                    used.add(self.resolve(other, name))
        for kind in ("assembly", "part"):
            tops = [n for n in names if self.files[n].kind == kind and n not in used]
            tops = [n for n in tops if n.rsplit("/", 1)[-1] in ("main.asm", "main.part")] or tops
            if len(tops) == 1:
                return tops[0]
            if len(tops) > 1:
                raise Trouble(
                    tr("Which of these is the design? No other file uses them: {files}.", files=", ".join(tops[:12])),
                    0,
                    "refused",
                )
        if len(names) == 1:
            return names[0]
        raise Trouble(tr("These files all use each other, so none of them is the design."), 0, "refused")

    def resolve(self, name, user):
        """The file that is meant by a name in the file `user` (beside it, or from the top)."""
        name = re.sub(r"\.txt$", "", name)
        folder = user.rsplit("/", 1)[0] + "/" if "/" in user else ""
        return folder + name if folder + name in self.files else name

    def drawing(self, name, user, line):
        """The bytes of the SVG or DXF that is meant by a name in the file `user`."""
        folder = user.rsplit("/", 1)[0] + "/" if "/" in user else ""
        for wanted in (folder + name, name):
            if wanted in self.drawings:
                self.drawn.add(wanted)
                return files.bytes_of(self.drawings[wanted])
        if files.leads_out(name):
            raise Trouble(tr('"{name}" is outside the folder of this design, and nothing is read from there.', name=name), line)
        raise Trouble(tr('The file "{name}" is not among the files that came along.', name=name), line)

    def get(self, name, given, use, line, user=""):
        """The PART or ASSEMBLY of a file with these values (made once for equal values)."""
        name = self.resolve(name, user)
        file = self.files.get(name)
        if file is None:
            raise Trouble(tr('The file "{name}" is not among the files that came along.', name=name), line)
        self.reached.add(name)
        if file.error is not None:
            raise Trouble(tr('"{name}" could not be read (line {line}: {reason})', name=name, line=file.error.line, reason=file.error.reason), line)
        if name in self.chain:
            circle = self.chain[self.chain.index(name) :] + [name]
            raise Trouble(tr("These files use each other in a circle: {files}.", files=" > ".join(circle)), line)
        if len(self.chain) >= MAX_CHAIN:
            raise Trouble(tr("Files use each other more than {count} deep.", count=MAX_CHAIN), line)
        asked = (name, tuple(sorted((k, q.value) for k, q in given.items())))
        if asked in self.made:
            return self.made[asked]
        if len(self.made) >= MAX_PARTS:
            raise Trouble(tr("This design has more than {count} different parts.", count=MAX_PARTS), line)
        self.chain.append(name)
        try:
            maker = (_Assembly if file.kind == "assembly" else _Part)(self, file, self.free_id(name, given, use))
            done = maker.make(given)
        finally:
            self.chain.pop()
        same = (name, "values", tuple((p["id"], p["value"]) for p in done["params"] if not p["let"]))
        if same not in self.made:
            self.made[same] = done
            (self.assemblies if file.kind == "assembly" else self.parts).append(done)
        self.made[asked] = self.made[same]
        return self.made[asked]

    def step_file(self, name, user, line):
        """{"step": its name among the files, "stamp": what tells its content from another} of a STEP file that the file
        `user` names."""
        plain = re.sub(r"\.txt$", "", name)
        folder = user.rsplit("/", 1)[0] + "/" if "/" in user else ""
        own = [n for n, row in self.steps.items() if row.get("own") and n == plain.rsplit("/", 1)[-1]]  # (given by itself)
        for wanted in [folder + plain, plain] + own:
            if wanted in self.steps:
                return {"step": wanted, "stamp": files.stamp(self.steps[wanted])}
        raise Trouble(tr("{file} did not come along. Put that STEP file beside this one, in the same folder or zip, and import "
                      "the design again (an AI app gives its path as step_path).", file=plain), line)  # fmt: skip

    def free_id(self, name, given, use):
        """lid.part, or lid.part@tall_lid for the values that the use tall_lid gives."""
        wanted = "%s@%s" % (name, use) if given and use else name
        taken, out, n = {p["id"] for p in self.parts + self.assemblies}, wanted, 2
        while out in taken:
            out, n = "%s~%d" % (wanted, n), n + 1
        return out

    def many(self, thing):
        """How many parts stand in a thing: assemblies of assemblies soon come to millions."""
        if "joints" not in thing:
            return 1
        if thing["id"] not in self.placed:
            inner = ((u["copies"], self.by_id(u.get("part") or u["assembly"])) for u in thing["uses"])
            self.placed[thing["id"]] = sum(copies * self.many(of) for copies, of in inner)
        return self.placed[thing["id"]]

    def by_id(self, wanted):
        for thing in self.parts + self.assemblies:
            if thing["id"] == wanted:
                return thing
        raise KeyError(wanted)

    def roles(self, main):
        """Which parts are used in the design, and which only shape others (tools)."""
        used, todo = {main["id"]}, [main]
        while todo:
            for use in todo.pop().get("uses", []):
                wanted = use.get("part") or use.get("assembly")
                if wanted and wanted not in used:
                    used.add(wanted)
                    thing = self.by_id(wanted)
                    if "joints" in thing:
                        todo.append(thing)
        for part in self.parts:
            part["role"] = "used" if part["id"] in used else "tool"


class _Maker:
    """What a part and an assembly have in common: params, lets, uses, places, sayings."""

    def __init__(self, design, file, given_id):
        self.design, self.file, self.id = design, file, given_id
        self.placed = 0  # parts that its uses bring in
        later = {s.name: s.line for s in reversed(file.statements) if s.name}
        self.reader = Reader(later, self.source, self.param_of, design.spent, file.version != "2")
        self.reader.drawing = lambda name, line: design.drawing(name, file.name, line)
        self.out = {"id": given_id, "file": file.name, "title": file.title, "note": file.note}
        self.out.update({"given": {}, "params": [], "uses": [], "findings": [], "sayings": []})
        self.given = {}
        self.known = set()  # `let`s whose kind the file itself says

    # ---- the frame of it

    def make(self, given):
        self.given = given
        self.out["given"] = {name: num(value) for name, value in given.items()}
        params = [s.name for s in self.file.statements if s.word == "param"]
        for name in given:
            if name not in params:
                known = tr("It has {params}.", params=", ".join(params)) if params else tr("It has none.")
                trouble = unknown(tr('Unknown param of {file}: "{word}".', file=self.file.name), name, params)
                trouble.reason = tjoin(" ", [trouble.reason, known])
                raise trouble
        for statement in self.file.statements:
            self.one(statement)
        self.end()
        return self.out

    def one(self, statement):
        """One line, whatever is in it."""
        try:
            if statement.error is not None:
                raise statement.error
            if statement.off and statement.word not in ("define", "sketch", "frame"):
                self.tell(statement, tr("This line is switched off in the file."))
                return
            if statement.name and statement.word not in SAYINGS and statement.name in self.reader.names:
                raise Trouble(tr('The name "{name}" is given a second time.', name=statement.name), statement.line)
            word = statement.word
            if word in SAYINGS:
                saying = {"word": word, "id": statement.name, "text": statement.text, "line": statement.line}
                self.out["sayings"].append(saying)
                return
            self.reader.placed, self.reader.placing = [], statement.name
            self.do(statement)
        except Trouble as trouble:
            self.failed(statement, trouble.at(statement.line))
        except RecursionError:
            self.failed(statement, Trouble(tr("This is nested too deeply."), statement.line))

    def do(self, statement):
        handler = getattr(self, "do_" + statement.word, None)
        if handler is None:
            raise Trouble(tr('"{word}" does not belong in this file.', word=(statement.word or statement.text)), statement.line)
        handler(statement)

    def failed(self, statement, trouble):
        """A line that could not be read or converted."""
        if statement.off:
            self.tell(statement, tr("This line is switched off in the file, and cannot be read: {reason}", reason=trouble.reason))
            return
        level = "note" if statement.word in LOOKS else None
        self.out["findings"].append(found_by(self.file.name, trouble, statement, level, statement.name))
        if statement.name and statement.name not in self.reader.names:
            self.reader.names[statement.name] = Entry("broken", None, statement.line)

    def tell(self, statement, sentence, line=None):
        self.out["findings"].append(
            finding(self.file.name, line or statement.line, sentence, statement.text, statement.name, "note")
        )

    def end(self):
        for line, sentence in self.reader.remarks:
            self.out["findings"].append(finding(self.file.name, line, sentence, level="note"))
        if self.out["sayings"]:
            words = sorted({s["word"] for s in self.out["sayings"]})
            self.out["findings"].append(
                finding(
                    self.file.name,
                    self.out["sayings"][0]["line"],
                    tr("These lines change no shape and are kept as text only: {words}.", words=", ".join(words)),
                    level="note",
                )
            )
        self.kinds_of_lets()

    def step(self, statement, op):
        """The fields that every step, use and joint has."""
        out = {"op": op, "id": statement.name, "key": "%s#%s" % (self.id, statement.name)}
        out["title"] = title_of(statement.name or op)
        out.update(file=self.file.name, line=statement.line, note=statement.note, text=statement.text)
        if statement.off:
            out["off"] = True
        return out

    def own_frames(self, statement):
        """The frames that a line writes out in place of a name, as steps of their own above it."""
        for k, place in enumerate(self.reader.placed, start=1):
            out = self.step(statement, "frame")
            out["id"] = self.reader.no_name % (statement.name, k)
            out.update(key="%s#%s" % (self.id, out["id"]), title="Place of " + out["title"], note=None, **place)  # no-tr
            self.out["steps"].append(out)

    def keep(self, statement, kind, value=None, op=None):
        """What a name means from now on."""
        if statement.name:
            self.reader.names[statement.name] = Entry(kind, value, statement.line, op)

    # ---- params and lets

    def do_param(self, statement):
        if self.reader.strict:
            self.param_by_its_unit(statement)
            return
        name, kind = statement.name, statement.more["kind"]
        if kind not in KINDS:
            raise unknown(tr('Unknown kind of param "{word}".'), kind, KINDS, statement.line)
        unit, deg, gram = KINDS[kind]
        out = {"id": name, "key": "%s#%s" % (self.id, name), "line": statement.line, "note": statement.note}
        out.update(kind=kind, unit=unit, let=False, given=name in self.given, label=statement.more.get("label"))
        found = self.reader.number(statement.value)
        if name in self.given:
            out["own"], found = num(self.in_kind(found, deg, gram, statement)), self.given[name]
            found = Quantity(found.value, found.deg, found.gram)
        found = self.in_kind(found, deg, gram, statement)
        if kind == "count" and found.value != int(found.value):
            raise Trouble(tr("A count is a whole number, not {found}.", found="%g" % (found.value),), statement.line)
        made = num(found)
        out["value"], out["formula"] = number(made), values.formula(made)
        out["min"] = out["max"] = None
        if "range" in statement.more:
            out["min"], out["max"] = self.reader.read_range(statement.more["range"], bool(deg))
            if not number(out["min"]) <= found.value <= number(out["max"]):
                self.tell(
                    statement,
                    tr("{name} is {found}, outside its own range {least} to {most}.", name=name, found="%g" % (found.value,), least="%g" % (number(out["min"]),), most="%g" % (number(out["max"]),)),
                )
        self.out["params"].append(out)
        self.keep(statement, "number", values.named(name, found.value, kind))

    def param_by_its_unit(self, statement):
        """A param of version 3: its number says what it is, but for the kinds that share their unit (WORDED)."""
        name, more = statement.name, statement.more
        found, dims = self.reader.number(statement.value), None
        kind = more.get("kind")
        if kind is not None and kind not in KINDS:
            raise unknown(tr('Unknown kind of param "{word}".'), kind, KINDS, statement.line)
        if kind is not None:
            dims = units.dims_of_kind(kind, KINDS[kind][0])
        dims = found.dims if dims is None else dims
        if not found.nothing and found.dims not in (None, dims):
            raise Trouble(tr("{name} is a {kind}, and this is {found}.", name=name, kind=kind, found=values.unit_words(found)), statement.line)
        kind = kind or units.KINDS.get(dims, "ratio")
        if kind == "temperatureChange" and statement.value.kind == "num" and statement.value.named:
            told = units.unit(statement.value.named)  # (18 degF warmer is 10 K, not -7.8 degC)
            found = Quantity(float("%.12g" % (found.value - told.value(0))), found.deg, found.gram, dims=found.dims)
        own, line = found, statement.line
        if name in self.given:
            found = self.given[name]
            if not found.nothing and found.dims not in (None, dims):
                raise Trouble(tr("{name} is {wanted} here, and {found} where {file} is used.", 
                    name=name, wanted=units.words(dims), found=values.unit_words(found), file=self.file.name), line)  # fmt: skip
        found = values.Quantity(found.value, *units.old(dims)[:2], found.tree, found.guess, found.size, dims)
        if kind == "temperature" and _in_kelvin(statement.value) and name not in self.given:
            found = values.total([("+", found), ("+", values.Quantity(units.ZERO_K, dims=dims))])
            if found.fixed:
                found = Quantity(float("%.12g" % found.value), found.deg, found.gram, dims=found.dims)
        if kind == "count" and found.value != int(found.value):
            raise Trouble(tr("A count is a whole number, not {found}.", found="%g" % (found.value),), line)
        out = {"id": name, "key": "%s#%s" % (self.id, name), "line": line, "note": statement.note}
        out.update(kind=kind, unit=KINDS[kind][0], let=False, given=name in self.given, label=more.get("label"))
        if name in self.given:
            out["own"], found = num(own), values.Quantity(found.value, found.deg, found.gram, dims=dims)
        made = num(found)
        out["value"], out["formula"], out["min"], out["max"] = number(made), values.formula(made), None, None
        if "range" in more:
            out["min"], out["max"] = self.reader.read_range(more["range"], bool(units.old(dims)[0] == 1 and kind == "angle"))
            if not number(out["min"]) <= found.value <= number(out["max"]):
                self.tell(statement, tr("{name} is {found}, outside its own range {least} to {most}.", name=name, found="%g" % (found.value,), least="%g" % (number(out["min"]),), most="%g" % (number(out["max"]),)))  # fmt: skip
        if kind == "ratio" and dims != units.NONE:
            self.tell(statement, tr("{name} is {kind}. Fission has no such unit: it is kept as the bare number {number}.", name=name, kind=units.words(dims), number="%g" % (found.value,)))  # fmt: skip
        self.out["params"].append(out)
        self.design.dims[self.id, name] = dims
        self.keep(statement, "number", values.named(name, found.value, kind, dims))

    def in_kind(self, found, deg, gram, statement):
        """A plain number is read in the param's own unit."""
        if (found.deg, found.gram) == (deg, gram):
            return found
        if found.deg or found.gram:
            raise Trouble(
                tr("{name} is a {kind}, and this is {found}.", name=statement.name, kind=statement.more["kind"], found=values.unit_words(found)),
                statement.line,
            )
        return Quantity(found.value, deg, gram, found.tree)

    def do_let(self, statement):
        node, reader = statement.value, self.reader
        name = called_name(node)
        if name == "formula":
            body = dict(node.named)
            if list(body) != ["is"]:
                raise Trouble(tr("formula() needs is: and what it is."), statement.line)
            names = [word_of(n) for n in node.items[1:]]
            if None in names or len(set(names)) != len(names):
                raise Trouble(tr("formula() takes the names of its values, then is:."), statement.line)
            self.keep(statement, "formula", (names, body["is"]))
            return
        if name in ("ball", "limb", "slab", "group"):
            raise Trouble(tr("Shapes for sculpt make a mesh and cannot be converted."), statement.line, mesh=True)
        found = reader.value(node)
        if isinstance(found, str):
            self.keep(statement, "text", found)
        elif isinstance(found, Quantity):
            self.let_number(statement, found)
        else:
            self.keep(statement, "list", found)

    def let_number(self, statement, found):
        kind = {(1, 0): "angle", (0, 1): "mass", (0, 0): "length"}.get((found.deg, found.gram), "ratio")
        if found.dims is not None:  # (version 3 knows)
            kind = units.KINDS.get(found.dims, "ratio")
            self.known.add(statement.name)
        made = num(found)
        out = {"id": statement.name, "key": "%s#%s" % (self.id, statement.name), "line": statement.line}
        out.update(note=statement.note, kind=kind, unit=KINDS[kind][0], let=True, given=False, label=None)
        out.update(value=number(made), formula=values.formula(made), min=None, max=None)
        self.out["params"].append(out)
        tree = ("name", statement.name)
        self.keep(statement, "number", Quantity(found.value, found.deg, found.gram, tree, dims=found.dims))

    def kinds_of_lets(self):
        """A `let` has no kind of its own: it is told from what it is made of, or used for."""
        units = {p["id"]: p["unit"] for p in self.out["params"]}
        for let in self.out["params"]:
            if not let["let"] or let["kind"] != "length" or let["id"] in self.known:
                continue
            if let["formula"] is None:
                kind = "count" if let["id"] in self.reader.counted else "length"
            else:
                dims = values.dims_of(let["formula"], units)
                kind = "length" if dims in (None, {"mm": 1}) else {"deg": "angle"}.get("".join(dims), "ratio")
                if dims and kind == "ratio":
                    kind = {"mm^2": "area", "mm^3": "volume"}.get(
                        "*".join("%s^%d" % d for d in sorted(dims.items())), "ratio"
                    )
            let["kind"], let["unit"] = kind, KINDS[kind][0]
            units[let["id"]] = let["unit"]

    # ---- other files

    def source(self, name, node):
        """What import("...") brings in: a drawn part, a STEP or a mesh."""
        ending = re.sub(r"\.txt$", "", name.lower()).rsplit(".", 1)[-1]
        if ending == "part":
            done = self.design.get(name, {}, None, node.line, self.file.name)
            self.whole(done, node)
            return {"part": done["id"]}
        if ending in ("stl", "obj", "3mf"):
            raise Trouble(
                tr("{name} is a triangle mesh. Meshes cannot be converted yet.", name=name), node.line, mesh=True
            )
        if ending in ("step", "stp"):
            return self.design.step_file(name, self.file.name, node.line)
        raise Trouble(tr("import() takes a .part or a .step file, not {name}.", name=name), node.line)

    def whole(self, part, node):
        """A part that is not finished cannot shape another one."""
        if part.get("stop_at") is not None:
            step = part["steps"][part["stop_at"]]
            raise Trouble(
                tr("It needs {file}, which stops at its line {line}: {reason}", file=part["file"], line=step["line"], reason=step["cannot"]),
                node.line,
            )

    def param_of(self, use, name, line):
        """The value of `lid.wall`: a param of a part that this file uses."""
        part = self.design.by_id(self.reader.names[use].value["part"])
        for param in part["params"]:
            if param["id"] == name:
                _unit, deg, gram = KINDS[param["kind"]]
                dims = self.design.dims.get((part["id"], name))
                return Quantity(float(param["value"]), deg, gram, ("name", "%s.%s" % (use, name)), dims=dims)
        known = [p["id"] for p in part["params"]]
        raise unknown(tr('Unknown param of {file}: "{word}".', file=part["file"]), name, known, line)

    def do_use(self, statement):
        node, reader = statement.value, self.reader
        kind = called_name(node)
        if kind not in ("part", "assembly"):
            raise Trouble(tr('use needs part("...") or assembly("...").'), statement.line)
        out, given = self.step(statement, "use"), {}
        out["mirror"], out["copies"] = None, 1
        for key, part in node.named:
            if key == "mirror":
                out["mirror"] = self.mirror(part)
            elif key == "copies":
                out["copies"] = number(reader.read_count(part))
                if out["copies"] < 1:
                    raise Trouble(tr("copies: has to be 1 or more."), part.line)
            else:
                given[key] = part
        if kind == "assembly" and self.file_of(node, kind).lower().endswith((".step", ".stp")):
            done = self.step_assembly(statement, given)
        else:
            given = {key: reader.number(part) for key, part in given.items()}
            done = self.used_file(node, kind, statement.name, given)
            out["given"] = {key: num(value) for key, value in given.items()}
        out.setdefault("given", {})
        self.placed += out["copies"] * self.design.many(done)
        if self.placed > MAX_PLACED:
            raise Trouble(tr("More than {count} parts would stand in this design.", count=MAX_PLACED), statement.line)
        out[kind] = done["id"]
        self.out["uses"].append(out)
        self.keep(statement, kind, {kind: done["id"]})

    def file_of(self, node, kind):
        """The name of the file in part("...") or assembly("...")."""
        if len(node.items) != 2:
            raise Trouble(tr("{kind}() needs the name of one file.", kind=kind), node.line)
        return re.sub(r"\.txt$", "", self.reader.read_string(node.items[1]), flags=re.IGNORECASE)

    def used_file(self, node, kind, use, given=None):
        """The part or assembly that part("...") or assembly("...") names; given: its values (None: those behind the name)."""
        name = self.file_of(node, kind)
        ending = name.lower().rsplit(".", 1)[-1]
        if ending != ("part" if kind == "part" else "asm"):
            if ending in ("step", "stp"):
                raise Trouble(tr('{name} is a STEP file: use it with assembly("{name}"), or import it in a part.', name=name), node.line)
            said = tr("{name} cannot be used part by part: only .part, .asm and STEP files can.", name=name)
            raise Trouble(said, node.line, mesh=ending in ("stl", "obj", "3mf"))
        if given is None:
            given = {key: self.reader.number(part) for key, part in node.named}
        try:
            return self.design.get(name, given, use, node.line, self.file.name)
        except Trouble as trouble:  # (its line is one of the other file)
            trouble.line = node.line
            raise

    def step_assembly(self, statement, options):
        """assembly("cart.step", only: [...]): what is in the file, as an assembly of the plan."""
        name = self.file_of(statement.value, "assembly")
        for key in options:
            if key not in step_parts.OPTIONS:
                raise unknown(tr('Unknown option of a STEP file "{word}".'), key, step_parts.OPTIONS + ("mirror", "copies"), statement.line)
        told = self.design.step_file(name, self.file.name, statement.line)
        known = step_parts.tree(self.design.steps[told["step"]], statement.line)
        return step_parts.Line(self, statement, told, known).thing(options)

    def count(self, node):
        """A whole number, from 0."""
        return int(number(self.reader.read_count(node)))

    def say(self, statement, sentence):
        """What a line cannot bring in, while the rest of it does."""
        self.out["findings"].append(finding(self.file.name, statement.line, sentence, statement.text, statement.name))

    def mirror(self, node):
        """yz, none, or [none, yz][side]: a choice that a param makes."""
        if node.kind == "index" and node.items[0].kind == "list":
            index = self.reader.number(node.items[1])
            choices = node.items[0].items
            if index.value != int(index.value) or not 0 <= index.value < len(choices):
                raise Trouble(tr("This list has no [{index}].", index="%g" % (index.value),), node.line)
            self.reader.remark(node.line, tr("Whether this part is mirrored depends on a param: it is decided once."))
            node = choices[int(index.value)]
        word = self.reader.read_word(node, ("none", "xy", "xz", "yz"))
        return None if word == "none" else word

    # ---- places

    def do_frame(self, statement):
        out = self.step(statement, "frame")
        out.update(self.reader.read_place(statement.value))
        self.add_frame(statement, out)
        if not statement.off:
            self.keep(statement, "frame", statement.name)


class _Part(_Maker):
    def __init__(self, design, file, given_id):
        _Maker.__init__(self, design, file, given_id)
        self.called = None
        self.out.update(
            {"role": "used", "material": None, "color": None, "face_colors": [], "made": [], "bought": False}
        )
        self.out.update({"designation": None, "mass": None, "com": None, "steps": [], "stop_at": None})

    def failed(self, statement, trouble):
        _Maker.failed(self, statement, trouble)
        if statement.word in ("define", "sketch", "frame", "") and not statement.off:
            op = called_name(statement.value) if statement.value is not None else None
            if statement.word in ("sketch", "frame"):
                op = statement.word
            step = self.step(statement, op or "unknown")
            step["cannot"] = trouble.reason
            if trouble.level == "note":  # (a brace too few at the end)
                return
            self.out["steps"].append(step)
            if self.out["stop_at"] is None:
                self.out["stop_at"] = len(self.out["steps"]) - 1

    def add_frame(self, statement, out):
        self.out["steps"].append(out)

    # ---- what the part is made of

    def do_material(self, statement):
        out = {"name": statement.value, "density": None, "line": statement.line}
        if "density" in statement.more:
            out["density"] = self.reader.number(statement.more["density"]).value
        self.out["material"] = out

    def do_color(self, statement):
        if not re.match(r"#[0-9a-fA-F]{6}$", statement.value):
            raise Trouble(tr("A color is written like #8a8f98, not {text}.", text=statement.value[:40]), statement.line)
        if "face" in statement.more:
            faces = self.reader.read("faces", statement.more["face"])
            self.out["face_colors"].append({"face": faces, "color": statement.value, "line": statement.line})
        else:
            self.out["color"] = statement.value

    def do_mass(self, statement):
        self.out["mass"] = self.reader.number(statement.value).value

    def do_com(self, statement):
        self.out["com"] = self.reader.read_point(statement.value)

    def do_bought(self, statement):
        self.out["bought"] = True

    def do_made(self, statement):
        out = {"by": statement.value, "label": statement.more.get("label")}
        out["material"] = statement.more.get("material")
        if "with" in statement.more:  # (how it is printed, what to look out for)
            self.out["sayings"].append(
                {"word": "made by", "id": statement.name, "text": statement.text, "line": statement.line}  # no-tr
            )
        self.out["made"].append(out)

    do_or = do_made

    def do_designation(self, statement):
        self.called = statement  # (it may use a param that stands below it)

    def end(self):
        if self.called is not None:
            try:
                self.designation(self.called)
            except Trouble as trouble:
                self.failed(self.called, trouble.at(self.called.line))
        _Maker.end(self)

    def designation(self, statement):
        def filled(match):
            name, _colon, unit = match.group(1).partition(":")
            found = self.reader.entry(name.strip(), statement.line)
            if found.kind != "number":
                raise Trouble(tr('"{name}" is no number.', name=name), statement.line)
            told = units.unit(unit.strip()) if self.reader.strict and unit.strip() else None
            times = told.times if told else 25.4 if unit.strip() == "inch" else 1.0
            value = found.value.value / times + (told.zero if told else 0.0)
            return "%.6g" % value

        self.out["designation"] = re.sub(r"\{([^{}]*)\}", filled, statement.value)

    # ---- steps

    def do_sketch(self, statement):
        out = self.step(statement, "sketch")
        plane = self.reader.read_plane(statement.more["on"])
        if "at" in statement.more:
            if plane["on"] != "face":
                raise Trouble(tr("at moves the zero point of a sketch on a face only."), statement.line)
            plane["origin"] = self.reader.read_point(statement.more["at"])
        elif plane["on"] == "face":
            plane["origin"] = None
        out["plane"] = plane
        out.update(Sketch(self.reader, statement).read())
        if plane["on"] != "face" and rims.asked(out):
            line = next(shape["line"] for shape in out["shapes"] if shape["kind"] == "outline")
            raise Trouble(tr("outline() is the edge of a face: this sketch is not on a face."), line)
        self.own_frames(statement)
        self.out["steps"].append(out)
        if not statement.off:
            self.keep(statement, "sketch", statement.name)

    def do_define(self, statement):
        node = statement.value
        name = called_name(node)
        if name is None:
            raise Trouble(tr("A line that begins with a name makes a feature, such as extrude(...)."), statement.line)
        if name in MESH_FEATURES:
            raise Trouble(
                tjoin(" ", [tr("{name} cannot be converted yet.", name=name), MESH_FEATURES[name]]), statement.line, mesh=True
            )
        if name not in FEATURES:
            if name in OTHER_WORDS:
                meant = OTHER_WORDS[name]
                raise Trouble(
                    tjoin(" ", [tr('Unknown feature "{word}".', word=name), tr('Did you mean "{word}"?', word=meant)]), statement.line, meant=meant
                )
            raise unknown(tr('Unknown feature "{word}".'), name, list(FEATURES) + list(MESH_FEATURES), statement.line)
        out = self.step(statement, name)
        out.update(self.options(name, node))
        check = getattr(self, "check_" + name, None)
        if check is not None:
            check(out, statement)
        self.own_frames(statement)
        if self.out["stop_at"] is None:
            rims.moved_to_use(self.out["steps"], out)
        self.out["steps"].append(out)
        if not statement.off:
            self.keep(statement, "step", statement.name, name)

    def options(self, name, node):
        first, more, kinds = FEATURES[name]
        first, more = fields(first), more.split()
        options = self.reader.options(node, [f[0] for f in first], more)
        if "loft" in options:
            kinds = dict(kinds, **FEATURES["loft"][2])  # (cut(loft: ..., to: a point))
        if "where" in options:
            raise Trouble(
                tr("cut(where: ...) cannot be converted yet: it makes a triangle mesh by a formula."),
                node.line,
                mesh=True,
            )
        out = {}

        def read(word, kind):
            self.reader.layout = None
            out[word] = self.reader.read(kind, options[word])
            if word == "at" and isinstance(out[word], list) and self.reader.layout is not None:
                out["layout"] = self.reader.layout

        for word, kind, may in first:
            if word in options:
                read(word, kind)
            elif not may:
                raise Trouble(tr("{name}() needs its {option}.", name=name, option=word), node.line)
        for word in more:
            if word not in options:
                continue
            read(word, kinds.get(word) or OPTION_KINDS[word])
        if "import" in out:
            for word in SOURCE.split():
                if word in out:
                    out["import"][word] = out.pop(word)
        return out

    # ---- what each feature needs

    def above(self, out, statement, *words):
        for word in words:
            if word in out and number(out[word]) <= 0:
                raise Trouble(tr("{name} has to be larger than 0.", name=title_of(word)), statement.line)

    def check_extrude(self, out, statement):
        if ("height" in out) == ("to" in out):
            raise Trouble(tr("An extrude needs its height, or to: the face it ends at."), statement.line)
        self.above(out, statement, "height")

    def check_cut(self, out, statement):
        ways = ["import", "above", "below", "loft", "along", "skin", "sew", "surface"]
        found = [w for w in ways + ["sketch"] if w in out]
        if len(found) != 1:
            raise Trouble(
                tr("A cut needs a sketch, or one of import:, loft:, along:, above:, below:."), statement.line
            )
        self.above(out, statement, "depth")
        if out.get("outside") and "depth" in out:
            raise Trouble(tr("outside: true keeps what is inside the outline; depth: does not go with it."), statement.line)
        if "axis" in out and out["axis"] not in ("x", "y"):
            raise Trouble(tr("A sketch turns around its own axis x or y."), statement.line)

    def check_import(self, out, statement):
        return None

    def check_hole(self, out, statement):
        out.update(out.pop("on"))
        if "at" not in out:
            raise Trouble(tr("A hole needs at: where it is."), statement.line)
        if ("d" in out) == ("thread" in out):
            raise Trouble(tr("A hole needs d: (how wide it is) or thread:."), statement.line)
        self.above(out, statement, "d", "depth", "counterbore_d", "counterbore_depth", "countersink_d")
        if "counterbore_d" in out and "counterbore_depth" not in out:
            raise Trouble(tr("counterbore_d needs its counterbore_depth."), statement.line)

    def check_fillet(self, out, statement):
        if "between" in out:
            if ("r" in out) == ("full" in out):
                raise Trouble(tr("A fillet between two faces needs r: or full:."), statement.line)
        elif "edges" not in out or "size" not in out:
            raise Trouble(tr("A fillet needs its edges and its radius."), statement.line)
        elif isinstance(out["size"], list) and len(out["size"]) != len(out.get("at", [])):
            raise Trouble(tr("A fillet with several radii needs at: a point for each."), statement.line)
        self.sizes(out, statement)

    def check_chamfer(self, out, statement):
        if isinstance(out["size"], list) and (len(out["size"]) != 2 or "along" not in out):
            raise Trouble(tr("Two sizes need along: with the faces that the first one is measured on."), statement.line)
        self.sizes(out, statement)

    def sizes(self, out, statement):
        size = out.get("size", out.get("r", 1))
        if any(number(v) <= 0 for v in (size if isinstance(size, list) else [size])):
            raise Trouble(tr("Its size has to be larger than 0."), statement.line)

    def check_offset(self, out, statement):
        self.need(out, statement, "by")

    def check_shell(self, out, statement):
        self.need(out, statement, "wall")
        self.above(out, statement, "wall")

    def need(self, out, statement, *words):
        for word in words:
            if word not in out:
                raise Trouble(tr("{name}() needs {option}:.", name=out["op"], option=word), statement.line)

    def check_revolve(self, out, statement):
        self.need(out, statement, "axis")
        if out["axis"] not in ("x", "y"):
            raise Trouble(tr("A sketch turns around its own axis x or y."), statement.line)

    def check_repeat(self, out, statement):
        if "at" not in out:
            self.need(out, statement, "count", "by")

    def check_spin(self, out, statement):
        self.need(out, statement, "count", "about")

    def check_mirror(self, out, statement):
        self.need(out, statement, "across")

    def check_move(self, out, statement):
        if ("faces" in out) == ("between" in out) or ("by" in out) == ("to" in out):
            raise Trouble(tr("move() needs its faces or between:, and by: or to:."), statement.line)

    def check_split(self, out, statement):
        self.need(out, statement, "half")
        if ("by" in out) == ("surface" in out):
            raise Trouble(tr("split() needs by: a plane."), statement.line)

    def check_flange(self, out, statement):
        flat = out.get("flat")
        if ("length" in out) == (flat is not None and not isinstance(flat, bool)):
            raise Trouble(tr("flange() needs its length: as its second value, or as flat: that of its flat part."), statement.line)

    def check_lip(self, out, statement):
        self.need(out, statement, "along", "width", "height")

    def check_rib(self, out, statement):
        self.need(out, statement, "on", "thickness")

    def check_draft(self, out, statement):
        self.need(out, statement, "angle", "from")

    def check_thread(self, out, statement):
        self.need(out, statement, "pitch")

    def check_tube(self, out, statement):
        self.need(out, statement, "along")
        if "helix" not in out["along"]:
            self.need(out, statement, "d")

    def check_sweep(self, out, statement):
        self.need(out, statement, "along")


class _Assembly(_Maker):
    def __init__(self, design, file, given_id):
        _Maker.__init__(self, design, file, given_id)
        self.out.update({"frames": [], "joints": []})
        self.reader.param = None

    def add_frame(self, statement, out):
        self.out["frames"].append(out)

    def do_material(self, statement):
        self.tell(statement, tr("An assembly has no material of its own; its parts have theirs."))

    do_color = do_mass = do_bought = do_made = do_or = do_designation = do_material

    def do_define(self, statement):
        raise Trouble(tr("Features stand in a part's file, not in an assembly."), statement.line)

    def do_close(self, statement):
        self.do_joint(statement)

    def do_joint(self, statement):
        node, reader = statement.value, self.reader
        kind = called_name(node)
        if kind not in JOINTS:
            if kind == "rides":
                raise Trouble(tr("rides() (a roller on a cam) is not converted yet."), statement.line)
            raise unknown(tr('Unknown joint "{word}".'), kind or statement.text, JOINTS, statement.line)
        out = self.step(statement, "joint")
        options = reader.options(node, ["a", "b"], list(JOINT_OPTIONS))
        out.update(kind=kind, a=self.end_of(reader.need(options, "a", node)))
        out.update(b=self.end_of(reader.need(options, "b", node)), same_way=False, limits={}, at={})
        if statement.word == "close":
            out["close"] = True
        motions = JOINTS[kind]
        for word, part in options.items():
            if word in ("a", "b"):
                continue
            self.joint_option(out, motions, word, part)
        self.out["joints"].append(out)
        self.keep(statement, "joint", statement.name)

    def joint_option(self, out, motions, word, node):
        reader, kind = self.reader, JOINT_OPTIONS[word]
        base, _dash, which = word.partition("_")
        if base in ("limit", "at") and (which in ("x", "y", "z") or not which):
            motion = which or (motions[0] if motions else None)
            if motion not in motions:
                raise Trouble(tr("A {kind} joint has no {option}:.", kind=out["kind"], option=word), node.line)
            turns = motion in ("turn", "lean")
            if base == "at":
                out["at"][motion] = reader.read("angle" if turns else "num", node)
            elif motion == "lean":
                out["limits"][motion] = [0, reader.read("angle", node)]
            else:
                out["limits"][motion] = reader.read_range(node, turns)
        elif word in ("offset_a", "offset_b"):
            if node.kind == "list":  # ([[2, place(...)]]: for single frames of a set)
                rows = [row.items if row.kind == "list" and len(row.items) == 2 else None for row in node.items]
                if None in rows:
                    raise Trouble(tr("{option}: takes a place, or a list of [which one, place].", option=word), node.line)
                out[word] = [[number(reader.read_count(which)), reader.read_place(place)] for which, place in rows]
            else:
                out[word] = reader.read_place(node)
        elif word == "motor":
            out[word] = word_of(node)
        elif word == "follows":
            out[word] = _dotted(node)
        elif word == "ratio" and reader.strict:
            found = reader.number(node)
            turn = Quantity(360.0, 1, dims=units.dims_of("deg"))
            if found.dims == units.dims_of("mm/deg"):  # (a slide that follows a turn)
                out["per_turn"] = num(values.product([("*", found), ("*", turn)]))
            elif found.dims == units.dims_of("deg/mm"):
                out["per_turn"] = num(values.product([("*", turn), ("/", found)]))
            else:
                out[word] = num(reader.is_plain(found, node, "ratio"))
        else:
            out[word] = reader.read(kind, node)

    def end_of(self, node):
        """box.seat, hand.palm.wrist, a frame of the assembly, or world."""
        said = _dotted(node)
        if said is None:
            raise Trouble(tr("Here a frame such as box.seat should stand."), node.line)
        names = said.split(".")
        if names == ["world"]:
            return {"world": True}
        first = self.reader.entry(names[0], node.line)
        if first.kind == "frame" and len(names) == 1:
            return {"frame": names[0]}
        if first.kind not in ("part", "assembly") or len(names) < 2:
            raise Trouble(tr('"{name}" is not a frame; write the part, a dot and its frame.', name=said), node.line)
        thing = self.design.by_id(first.value[first.kind])
        for name in names[1:-1]:
            uses = {u["id"]: u for u in thing.get("uses", [])}
            if name not in uses or "joints" not in thing:
                raise unknown(tr('Unknown part of {file}: "{word}".', file=thing["file"]), name, uses, node.line)
            thing = self.design.by_id(uses[name].get("part") or uses[name].get("assembly"))
        if step_parts.frame_in(thing, names[-1], self.out["frames"]):
            return dict({"use": names[0], "frame": names[-1]}, **({"path": names[1:-1]} if len(names) > 2 else {}))
        frames = [s["id"] for s in thing.get("steps", thing.get("frames", [])) if s["op"] == "frame"]
        broken = [s["id"] for s in thing.get("steps", []) if s.get("cannot")]
        if names[-1] in broken:
            raise Trouble(tr("The frame {name} could not be read in {file}.", name=names[-1], file=thing["file"]), node.line)
        if "step" in thing:
            uses = [use["id"] for use in thing["uses"]]
            if names[-1] in uses:
                raise Trouble(tr('"{name}" is a part and not a frame: write a frame in this assembly, and name it here as {part}.<frame>.', name=said, part=names[0]), node.line)  # fmt: skip
            frames = ["world"] + [frame["id"] for frame in self.out["frames"]]
        if names[-1] not in frames:
            raise unknown(tr('Unknown frame of {file}: "{word}".', file=thing["file"]), names[-1], frames, node.line)
        out = {"use": names[0], "frame": names[-1]}
        if len(names) > 2:
            out["path"] = names[1:-1]
        return out


def _in_kelvin(node):
    return node.kind == "num" and node.named == "K"


def _dotted(node):
    """box.seat as a text, or None. (cart.bolt[1].tip: a part of an assembly by its number)"""
    if node.kind == "name":
        return node.value
    if node.kind == "index" and node.items[0].kind == "attr" and node.items[1].kind == "num":
        base, k = _dotted(node.items[0]), node.items[1].value
        return None if base is None or k != int(k) else sets.named(base, int(k))
    if node.kind == "attr":
        base = _dotted(node.items[0])
        return None if base is None else "%s.%s" % (base, node.value)
    return None

