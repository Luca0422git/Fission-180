# SPDX-License-Identifier: LGPL-2.1-or-later
"""The finished shapes of a Partdown design's parts, from the STEP file that came with it (no Qt).

A part with a line that Fission cannot build has them instead: it stands where the file has it, as a body without a
timeline. The file is read only when a part needs it. Which solid is whose: by the measures of the design's own export
when they are known, else by the parts' names, where the file has as many of a name as the design."""

import os
import re
import shutil
import tempfile
import zipfile

from . import files
from ..i18n import tr

COPY = re.compile(r"[:.]\d+|\d{3}")  # behind the name of a part that a STEP file has more than once
MARK = "#step"  # behind the id of a part: its stand-in
LARGEST = 300_000_000  # bytes of a STEP file unpacked from a zip


class NotFound(ValueError):
    """There is no shape for this part; the message says why."""


class Finished:
    def __init__(self, result, source, expected=None, solids=None):
        """source: what files.read() gave; solids: of a STEP file that was read already."""
        self.result, self.expected, self.solids = result, expected or {}, solids
        self.used = files.steps_named((source.get("files") or {}).values())  # (those are parts of it, not the design)
        self.steps = source.get("steps") or []
        self.files = [row for row in self.steps if row["name"].rsplit("/", 1)[-1] not in self.used]
        self.nodes = None  # what step_import.read_tree() gave

    def of(self, name):
        """(its use in the main assembly or None, its solids where the design has it) of a part, by its id. None when no
        STEP file came along; NotFound when there is one and it does not say."""
        if not self.solids and not self.files:
            return None
        uses = [row for row in _uses(self.result) if row[1] == name]
        plain = [path for path, _name, mirrored in uses if not mirrored]
        if uses and not plain:
            raise NotFound(tr("only mirror images of it are in the STEP file"))
        if self.expected and self.solids:
            from . import check

            for path in plain:
                found = check.nearest(self.solids, self.expected[path]) if path in self.expected else None
                if found is not None:
                    return path, [found]
        if self.solids and len(self.solids) == len(uses or [name]) == 1:
            return (plain or [None])[0], list(self.solids)
        return self._named(name, plain)

    def _named(self, name, plain):
        titles = {part["id"]: part["title"] or part["id"] for part in self.result["parts"]}
        there = self._there(titles[name])
        rows = [row for row in _uses(self.result) if titles[row[1]] == titles[name]]
        if not there:
            raise NotFound(tr('the STEP file has no "{part}"', part=titles[name]))
        if len(there) != max(1, len(rows)):
            raise NotFound(tr('the STEP file has {found} of "{part}", the design {wanted}', found=len(there), part=titles[name], wanted=len(rows)))
        for path in plain:
            return path, there[[row[0] for row in rows].index(path)]
        return None, there[0]

    def _there(self, title):
        """[the solids of each part with that name, in the file's order]"""
        from .. import exchange_core, step_import

        if self.nodes is None:
            with on_disk(self._file()) as path:
                try:
                    self.nodes = step_import.read_tree(path)
                except exchange_core.ExchangeError as exc:
                    raise NotFound(tr("the STEP file could not be used: {error}", error=str(exc)))
        if not self.result["assemblies"]:  # (a design of one part: all that is in the file)
            found = [_solids(self.nodes)]
        else:
            parts = [one for one in _all(self.nodes) if one["pieces"] and self._is(one["name"], title)]
            inner = self.nodes[0]["children"] if len(self.nodes) == 1 else self.nodes  # (without the whole design)
            # (another program's file: a component with that name, its bodies in it)
            found = [_solids([one]) for one in parts or self._topmost(inner, title)]
        return [solids for solids in found if solids]

    def _is(self, name, title):
        """Is this the part, or a copy of it as programs name them ("Pin", "Pin:2", "Pin.4", "Pin001")?"""
        if name == title:
            return True
        ending = name[len(title):] if name.startswith(title) else ""
        return bool(COPY.fullmatch(ending)) and all(name != part["title"] for part in self.result["parts"])

    def _topmost(self, nodes, title):
        for one in nodes:
            if self._is(one["name"], title):
                yield one
            else:
                yield from self._topmost(one["children"], title)

    def _file(self):
        """The one STEP file of this design: the only one, or the one named like its main file or title."""
        for row in self.files:
            if row.get("own") or (len(self.files) == 1 and not self.used):
                return row
        own = {self.result["main"].rsplit("/", 1)[-1].rsplit(".", 1)[0].lower(), (self.result["title"] or "").lower()}
        named = [f for f in self.files if f["name"].rsplit("/", 1)[-1].rsplit(".", 1)[0].lower() in own]
        if len(named) != 1:
            raise NotFound(tr("of the {count} STEP files that came along not one is named like the design", count="%d" % (len(self.files)),)
                           if len(self.files) > 1 else tr("{file} is not named like the design", file=self.files[0]["name"]))  # fmt: skip
        return named[0]


def _uses(result):
    """[("use" or "use.inner", the part's id, is it a mirror image)] of the main assembly, in the order of its lines."""
    things = {t["id"]: t for t in result["assemblies"]}

    def walk(assembly, path, mirrored):
        for use in assembly["uses"]:
            if use.get("off") or use.get("aside"):
                continue
            turned = mirrored != bool(use["mirror"])
            if "part" in use:
                yield path + use["id"], use["part"], turned
            else:
                yield from walk(things[use["assembly"]], path + use["id"] + ".", turned)

    return list(walk(result["assemblies"][-1], "", False)) if result["assemblies"] else []


def _all(nodes):
    """The nodes of step_import.read_tree() and those in them, in the file's order."""
    for one in nodes:
        yield one
        yield from _all(one["children"])


def _solids(nodes):
    return [piece[0] for one in _all(nodes) for piece in one["pieces"] if piece[0].Solids]


class on_disk:
    """The path of a STEP file; one in a zip is unpacked for as long as it is read."""

    def __init__(self, file):
        self.file, self.folder = file, None

    def __enter__(self):
        if "entry" not in self.file:
            return self.file["path"]
        self.folder = tempfile.mkdtemp(prefix="fission180-")
        path = os.path.join(self.folder, "design.step")
        try:
            with zipfile.ZipFile(self.file["path"]) as packed, packed.open(self.file["entry"]) as opened:
                with open(path, "wb") as out:
                    left = LARGEST
                    while left > 0:
                        data = opened.read(min(left, 1 << 20))
                        if not data:
                            return path
                        out.write(data)
                        left -= len(data)
            raise NotFound(tr("the STEP file in the zip is too large when it is unpacked"))
        except (OSError, RuntimeError, NotImplementedError, KeyError, zipfile.BadZipFile) as exc:
            self.__exit__()
            raise NotFound(tr("the STEP file in the zip could not be read ({error})", error=str(exc)))
        except NotFound:
            self.__exit__()
            raise

    def __exit__(self, *_told):
        if self.folder:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None


def put(design, part, shapes, place, title):
    """The solids as bodies in the component of a part, each with one step that has no numbers. place: of the component
    in the coordinates of the STEP file."""
    import FreeCAD as App

    from .. import insert, step_import

    home, made = design.homes.get(part["id"]), step_import.Made()
    pieces = [(shape, [], False, "") for shape in shapes]
    step_import._bodies(design.doc, home, pieces, App.Placement(place), False, title, made)
    step_import._finish_bodies(made, "")
    for body in made.bodies:
        body.Label = insert._unique_label(design.doc, title, set())
    return made.bodies
