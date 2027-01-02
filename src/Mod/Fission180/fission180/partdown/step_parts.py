# SPDX-License-Identifier: LGPL-2.1-or-later
"""A STEP file that an assembly uses part by part, as parts and uses of the plan (pure logic, no FreeCAD: what is in the
file comes from design_files.load(), or from what the design kept of it).

Each solid of the file is a part of its own, named after the part it belongs to: `long_bolt`, and `long_bolt[1]` for the
next one of that name. A part with one step (Insert STEP) stands for all copies of a solid; each use of it has the place
that the file gives it ("stands"). What is left out or replaced on one line holds for that line."""

import re
import unicodedata

from . import sets
from .evaluate import called_name, word_of
from .text import Trouble
from ..i18n import tr

NEAR = 1e-6  # mm: a part that is moved by less stands where it stood
OPTIONS = ("only", "without", "replace", "material")


def name_of(title):
    """ "Long bolt, M5" as a file writes it: long_bolt_m5"""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode("ascii").lower()
    name = re.sub(r"[^0-9a-z]+", "_", plain).strip("_") or "part"
    return "_" + name if name[0].isdigit() else name


def tree(row, line):
    """What is in a STEP file: [{"title", "solid": the number of the first solid that is the same one (None: a surface),
    "stands": the three rows of its place, "color"}], each copy a row, in the order of the file."""
    if "tree" not in row:
        if "path" not in row:
            raise Trouble(tr("{file} is needed again and did not come along this time: bring it in together with that STEP file.", file=row["name"]), line)  # fmt: skip
        try:
            from . import design_files
        except ImportError:
            raise Trouble(tr("What is in {file} can only be read in Fission 180.", file=row["name"]), line)
        why = design_files.load(row)
        if why:
            raise Trouble(why, line)
    return row["tree"]


def moved(old, new):
    """Does the STEP file have this use elsewhere than before?"""
    return "stands" in old and "stands" in new and any(abs(a - b) > NEAR for a, b in zip(old["stands"], new["stands"]))


def rows_of(stands):
    return tuple(tuple(stands[k : k + 4]) for k in (0, 4, 8))


class Line:
    """One line `use cart = assembly("cart.step", ...)`."""

    def __init__(self, maker, statement, told, known):
        self.maker, self.statement, self.told = maker, statement, told
        self.file, self.design = told["step"], maker.design
        self.rows, count = {}, {}  # {long_bolt[1]: its row}
        for row in known:
            name = name_of(row["title"])
            count[name] = k = count.get(name, -1) + 1
            self.rows[sets.named(name, k)] = row
        self.first = {}  # the number of a solid: the name of the first copy
        for name, row in self.rows.items():
            self.first.setdefault(row["solid"], name)

    def thing(self, options):
        """The assembly that the line stands for, among those of the design."""
        line, uses = self.statement.line, []
        stay = set(self.names(options["only"])) if "only" in options else set(self.rows)
        stay -= set(self.names(options["without"])) if "without" in options else set()
        if not stay:
            raise Trouble(tr("No part of {file} is left on this line.", file=self.file), line)
        instead, material = self.replaced(options.get("replace"), stay), self.materials(options.get("material"))
        out = {"id": self.design.free_id(self.file, True, self.statement.name), "file": self.maker.file.name}
        out.update(title=self.title(self.statement.name), note=None, given={}, params=[], uses=uses, findings=[], sayings=[])
        out.update(frames=[], joints=[], step=dict(self.told))
        for name, row in self.rows.items():
            if name not in stay:
                continue
            if name not in instead and row["solid"] is None:
                self.maker.say(self.statement, tr("{name} in {file} is a surface and not a solid: it was left out.", name=name, file=self.file))
                continue
            use = self.line(out["id"], name, "use", self.titled(name))
            use.update(mirror=None, copies=1, given={}, stands=list(row["stands"]))
            use["part"] = instead[name] if name in instead else self.part(name, row, material.get(name))
            uses.append(use)
        if not uses:
            raise Trouble(tr("{file} has no solid for this line, only surfaces.", file=self.file), line)
        self.design.assemblies.append(out)
        return out

    def part(self, name, row, material):
        """The part that all copies of a solid are; copies of another material are a part of their own."""
        first = self.first[row["solid"]]
        kinds = self.design.solids.setdefault((self.file, row["solid"]), [])  # (the materials that it has here)
        what = None if material is None else (material["name"], material["density"])
        if what not in kinds:
            kinds.append(what)
        k = kinds.index(what)
        made = "%s:%s" % (self.file, first) + ("~%d" % (k + 1) if k else "")
        if not any(part["id"] == made for part in self.design.parts):
            title = self.titled(first)
            step = self.line(made, "solid", "import", title)
            step["import"] = dict(self.told, solid=row["solid"], own=True)
            self.design.parts.append({
                "id": made, "file": self.file, "title": title, "note": None, "given": {}, "params": [], "uses": [],
                "findings": [], "sayings": [], "role": "used", "material": material, "color": row.get("color"),
                "face_colors": [], "made": [], "bought": False, "designation": None, "mass": None, "com": None,
                "steps": [step], "stop_at": None})  # fmt: skip
        return made

    def line(self, thing, name, op, title):
        """The fields that every step and use has."""
        said = self.statement
        return {"op": op, "id": name, "key": "%s#%s" % (thing, name), "title": title, "file": self.maker.file.name,
                "line": said.line, "note": None, "text": said.text}  # fmt: skip

    @staticmethod
    def title(name):
        said = name.replace("_", " ").strip()
        return said[:1].upper() + said[1:]

    def titled(self, name):
        """The name that the file has for a part, with its number from the second one on."""
        k = int(name[name.index("[") + 1 : -1]) if "[" in name else 0
        return "%s %d" % (self.rows[name]["title"], k + 1) if k else self.rows[name]["title"]

    # ---- what the options say

    def names(self, node):
        """[cover, long_bolt[2]]: the parts that are meant; a name without a number means all copies."""
        if node.kind != "list" or node.named:
            raise Trouble(tr("Here a list of parts of {file} should stand, such as [cover, bolt[1]].", file=self.file), node.line)
        return [name for item in node.items for name in self.meant(item)]

    def meant(self, node):
        name, k = word_of(node), None
        if node.kind == "index" and word_of(node.items[0]) is not None:
            name, k = word_of(node.items[0]), self.maker.count(node.items[1])
        if name is None:
            raise Trouble(tr("Here the name of a part of {file} should stand, such as cover or bolt[1].", file=self.file), node.line)
        kinds = {}
        for one in self.rows:
            kinds.setdefault(one.partition("[")[0], []).append(one)
        found = kinds.get(name) or kinds.get("_" + name.strip("_"))
        if found is None:
            said = {"file": self.file, "name": name, "parts": ", ".join(list(kinds)[:20])}
            if len(kinds) > 20:
                raise Trouble(tr('{file} has no part "{name}". Its parts: {parts} and more.', **said), node.line)
            raise Trouble(tr('{file} has no part "{name}". Its parts: {parts}.', **said), node.line)
        if k is None:
            return found
        if not 0 <= k < len(found):
            raise Trouble(tr("{file} has {count} of {name}, so there is no {name}[{number}] (the first one is [0]).", file=self.file, count=len(found), name=name, number=k),
                          node.line)  # fmt: skip
        return [found[k]]

    def replaced(self, node, stay):
        """{the name of a part: the id of the part that stands there instead}"""
        if node is None:
            return {}
        if node.kind != "list" or node.items:
            raise Trouble(tr('replace: takes a list such as [cover: part("cover.part")].'), node.line)
        out = {}
        for key, value in node.named:
            if called_name(value) != "part":
                raise Trouble(tr('In place of a part another one can stand: part("its_file.part").'), value.line)
            names = [name for name in self.meant(key) if name in stay]
            if names:
                part = self.maker.used_file(value, "part", "%s_%s" % (self.statement.name, name_of(names[0])))
                out.update({name: part["id"] for name in names})
        return out

    def materials(self, node):
        """{the name of a part: its material}, None for one that the line says nothing about."""
        if node is None:
            return {}
        out = {}
        single = node.kind != "list" or (not node.named and len(node.items) == 2 and node.items[1].kind != "str")
        rest = [node] if single else node.items
        if len(rest) > 1:
            raise Trouble(tr("Only one material can stand here without the name of a part."), node.line)
        for one in rest:
            out.update(dict.fromkeys(self.rows, self.material(one)))
        named = [] if single else [(self.meant(key), key, self.material(value)) for key, value in node.named]
        for names, _key, material in sorted(named, key=lambda row: row[1].kind == "index"):  # (one of several copies: last)
            out.update(dict.fromkeys(names, material))
        return out

    def material(self, node):
        """ "Brass" or ["Brass", 8400 kg/m3]"""
        reader, density = self.maker.reader, None
        if node.kind == "list" and len(node.items) == 2 and not node.named:
            node, density = node.items[0], reader.number(node.items[1]).value
        return {"name": reader.read_string(node), "density": density, "line": node.line}


def frame_in(thing, name, own):
    """A frame of the assembly that uses a STEP file as one of that file too, in its coordinates; `world` is its origin.
    own: the frames of the assembly. Makes it, and says whether there is one."""
    if "step" not in thing:
        return False
    if any(frame["id"] == name for frame in thing["frames"]):
        return True
    found = next((frame for frame in own if frame["id"] == name), None)
    if name == "world":
        found = {"op": "frame", "title": "World", "file": thing["file"], "line": thing["uses"][0]["line"], "note": None, "text": "",  # no-tr
                 "place": {"x": [1, 0, 0], "x_given": True, "z": [0, 0, 1], "origin": [0, 0, 0]}}  # fmt: skip
    if found is not None:
        thing["frames"].append(dict(found, id=name, key="%s#%s" % (thing["id"], name)))
    return found is not None
