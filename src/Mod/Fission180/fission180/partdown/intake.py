# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a Partdown design gets into Fission 180, for the window (partdown_ui.py) and the AI tool alike: which paths are
one, the plan with what cannot be converted, the build in a design, and a changed design brought into the one that was
imported before. FreeCAD is only needed for the build and the update."""

import os

from . import files, plan, store, telling
from ..i18n import tr

# What may be a Partdown design by its name; its first line says whether it is one. (Every design file is a zip too:
# any other ending is not looked into.)
ENDINGS = (".part", ".asm", ".txt", ".zip")
PACKED = ".partdown.zip"  # an uploaded design in a project folder: one card of the Data Panel
_seen = {}  # {path: (what it was then, answer)}: a drag over the window asks at every move


class Refused(ValueError):
    """Nothing of these files can come in; the message says why."""


def mine(path):
    """Is this folder or file a Partdown design? Never raises; any other .txt or .zip is not."""
    path = str(path or "")
    try:
        folder = os.path.isdir(path)
        if not folder and not path.lower().endswith(ENDINGS):
            return False
        stat = os.stat(path)
        now = (folder, stat.st_mtime_ns, stat.st_size)
        if _seen.get(path, (None,))[0] != now:
            if len(_seen) > 200:
                _seen.clear()
            _seen[path] = (now, files.looks_like(path))
        return _seen[path][1]
    except (OSError, ValueError):
        return False


def name_of(path):
    """ "Pen stand" for "/a/Pen stand.partdown.zip", "/a/Pen stand/" and "/a/Pen stand.asm.txt"."""
    name = os.path.basename(str(path).rstrip("/\\"))
    for ending in (PACKED, ".part.txt", ".asm.txt") + ENDINGS:
        if name.lower().endswith(ending) and len(name) > len(ending):
            return name[: -len(ending)]
    return name or "Design"


def look(source, main=None, beside=None):
    """(what files.read() gives, the plan) of a path or {name: text}; Refused when nothing in it can be built. beside:
    the path of a STEP file that belongs to it."""
    try:
        read = source if isinstance(source, dict) and "files" in source else files.read(source)
        read = with_step(read, beside)
        result = plan.make(read, main)
    except files.Refused as exc:
        raise Refused(exc.reason)
    why = telling.why_nothing(result)
    if why:
        raise Refused(why)
    _read_ahead(read.get("steps"), result)
    return read, result


def _read_ahead(rows, result):
    """The STEP files that the lines of the plan take in are read before the build begins (design_files.load says why)."""
    named = {step["import"].get("step") for part in result["parts"] for step in part["steps"] if isinstance(step.get("import"), dict)}
    wanted = [row for row in rows or () if row["name"] in named and "path" in row]
    if wanted:
        from . import design_files

        for row in wanted:
            design_files.load(row)  # (what is wrong with one is said at its line)


def with_step(read, beside):
    """What files.read() gave, and the STEP file at the path `beside`: one that a line names, or the design's own."""
    if not beside:
        return read
    if not os.path.isfile(beside):
        raise Refused(tr("There is no file {file}.", file=beside))
    name = os.path.basename(beside)
    others = [row for row in read.get("steps", ()) if row["name"].rsplit("/", 1)[-1] != name]
    return dict(read, steps=[{"name": name, "path": beside, "own": True}] + others)


def is_part_of(read, beside):
    """Does a line of the design take in the STEP file at this path? (Else it is the finished design.)"""
    return os.path.basename(beside) in files.steps_named(read["files"].values())


def pack(path, folder):
    """The design at `path` as one zip in `folder`: its Partdown files and the STEP file beside them. Returns the new
    file."""
    import tempfile
    import zipfile

    from .. import data_panel_core, versions
    from . import finished

    try:
        read = files.read(path)
    except files.Refused as exc:
        raise Refused(exc.reason)
    target = data_panel_core.upload_target(folder, name_of(path) + PACKED, ending=PACKED)
    with tempfile.TemporaryDirectory(prefix="fission180-") as beside:
        whole = os.path.join(beside, "design.zip")
        with zipfile.ZipFile(whole, "w", zipfile.ZIP_DEFLATED) as out:
            for name, text in sorted(read["files"].items()):
                if name.lower().endswith(files.DRAWINGS):
                    out.writestr(name, files.bytes_of(text))
                else:
                    out.writestr(name + ".txt", text)
            for step in read.get("steps", ()):  # (a part that cannot be built has its shape from there)
                with finished.on_disk(step) as beside:
                    out.write(beside, step["name"])
        versions.atomic_copy(whole, target)  # (whole or not at all)
    return target


def expected(told):
    """What a design should measure (the content of an expected.json as text or object, or its path), checked."""
    from . import check

    if not told:
        return None
    try:
        if isinstance(told, str) and not told.lstrip().startswith("{"):
            if not os.path.isfile(told):
                raise Refused(tr("There is no file {file}.", file=told))
            if os.path.getsize(told) > files.MAX_ALL:
                raise Refused(tr("{file} is too large for a list of expected values.", file=os.path.basename(told)))
            with open(told, encoding="utf-8") as handle:
                told = handle.read()
        return check.read_expected(told)
    except (check.CheckError, OSError, UnicodeError) as exc:
        raise Refused(str(exc))


def solids(path):
    """The solids of the STEP file of the same design: what the built parts are compared with."""
    import Part

    if not path:
        return None
    if not os.path.isfile(path):
        raise Refused(tr("There is no file {file}.", file=path))
    try:
        found = Part.read(path).Solids
    except Exception as exc:
        raise Refused(tr("{file} could not be read: {error}", file=os.path.basename(path), error=str(exc)))
    if not found:
        raise Refused(tr("There is no solid in {file}.", file=os.path.basename(path)))
    return found


def build(doc, source, result, insert=False, parent=None, tell=None, wanted=None, shapes=None):
    """The planned design in `doc`; the caller holds the undo step, and takes it back when this raises.

    insert: into a design that has work in it: a design of several parts gets a component of its own there, inside
    `parent`. tell(text, done, of): before each step; False cancels (design.Cancelled). Returns (what
    design.bring_in() says, the names of the components that hold it)."""
    from .. import components
    from . import build as building
    from . import design

    top = None
    if insert and (result["assemblies"] or len(result["parts"]) > 1):
        top = components.new_component(doc, result["title"] or "Design", parent)
        building.mark(top, store.WHOLE)
        parent = top
    before = {c.Name for c in components.list_components(doc)}
    report = design.bring_in(doc, source, result, parent, tell, wanted, shapes, undo=None, whole=top)
    made = [top] if top is not None else [c for c in components.list_components(doc) if c.Name not in before]
    return report, [c.Name for c in made]


# ---- a changed design into the one that was imported before


def imports(doc):
    """What of a design came from Partdown files and is still in it, the oldest first: [{"store": the name of the
    object that keeps it, "title", "files": names, "ids": the numbers of its objects, "in": label and name of the
    component (or body) that holds it}]."""
    from .. import components

    out = []
    for obj in store.stores(doc):
        kept = store.read(obj)
        if not kept:
            continue
        ids = store.ids_of(kept)
        here = [o for _key, o in store.marked(doc, ids) if components.is_component(o) or o.TypeId == "PartDesign::Body"]
        if not here:
            continue
        top = next((o for o in here if getattr(o, store.KEY) == store.WHOLE), here[0])
        out.append({"store": obj.Name, "title": kept.get("title") or kept["main"], "main": kept["main"],
                    "files": sorted(kept["files"]), "ids": ids, "in": (top.Label, top.Name)})  # fmt: skip
    return out


def at_component(doc, obj, found=None):
    """The import that a component belongs to: made by it, inside it, or the only one that is in it. None: none."""
    from .. import components

    found = imports(doc) if found is None else found
    above = obj
    while above is not None:
        mine_ = [one for one in found if above.ID in one["ids"]]
        if mine_:
            return mine_[-1]
        above = components.container_of(above)
    within, todo = set(), [obj]
    while todo:
        one = todo.pop()
        if one.ID not in within:
            within.add(one.ID)
            todo += list(getattr(one, "Group", ()))
    inside = [one for one in found if doc.getObject(one["in"][1]).ID in within]
    return inside[0] if len(inside) == 1 else None


def choose(doc, read, at=None):
    """Which import these files bring up to date: the one of the component `at`, or the one with the same files."""
    found = imports(doc)
    if not found:
        raise Refused(tr("Nothing in this design came from Partdown files, so there is nothing to bring up to date."))
    if at is not None:
        one = at_component(doc, at, found)
        if one is None:
            raise Refused(tr("{name} did not come from Partdown files.", name=at.Label))
        return one
    if len(found) == 1:
        return found[0]
    names = {name for name in read["files"] if not name.lower().endswith(files.DRAWINGS)}
    alike = [len(names.intersection(one["files"])) for one in found]
    best = [one for one, many in zip(found, alike) if many and many == max(alike)]
    if len(best) == 1:
        return best[0]
    raise Refused(tr("Say which one these files are for, by its component: {names}.", names=", ".join("%s (%s)" % one["in"] for one in best or found)))  # fmt: skip


def _alike(given, old):
    """Do two sets of files have one of the design's own in common? (A drawing can be in many designs.)"""
    return any(name in old and not name.lower().endswith(files.DRAWINGS) for name in given)


def laid_over(read, kept):
    """({"files", "main"}, its plan, notes) of an update: the files that were given in place of the ones the design was
    made of ("steps": the STEP files too). One that is not given stays as it was, as long as the design still needs it.
    Refused when none of them belongs to it."""
    old, given, main, notes = kept["files"], dict(read["files"]), kept["main"], []
    if not _alike(given, old):  # (one file by itself, out of a folder of the project)
        for name in list(given):
            same = [one for one in old if one.rsplit("/", 1)[-1] == name.rsplit("/", 1)[-1]]
            if len(same) == 1:
                given[same[0]] = given.pop(name)
    if main not in given:
        other = plan.make({"files": given, "main": read.get("main"), "left_out": []})
        new = other["main"]
        belongs = _alike(given, old) if main.endswith(".asm") else other["title"] == kept.get("title")
        if new and new not in old and new.endswith(main[-4:]) and belongs:
            notes.append(tr("{file} has another name now: {new}.", file=main, new=new))
            given[main] = given.pop(new)
    if not _alike(given, old):
        raise Refused(tr("None of these files belongs to {design}. It was made of {files}.",
            design=kept.get("title") or main, files=telling.listed(sorted(old))))  # fmt: skip
    source = {"files": dict(old, **given), "main": main, "left_out": read.get("left_out", []),
              "steps": _steps_over(read.get("steps") or [], kept)}  # fmt: skip
    result = plan.make(source)
    needed = {thing["file"] for thing in result["parts"] + result["assemblies"]} | {f["file"] for f in result["findings"]
                                                                                   if f["level"] != "note"}  # fmt: skip
    needed |= set(result["drawings"])
    spare = [name for name in old if name not in given and name not in needed]
    if spare:
        source["files"] = {name: text for name, text in source["files"].items() if name not in spare}
        result = plan.make(source)
    stay = sorted(name for name in source["files"] if name not in given)
    if stay:
        notes.append(tr("Not among these files, so they stay as they were: {files}.", files=telling.listed(stay)))
    return source, result, notes


def _steps_over(given, kept):
    """The STEP files of an update: those that came along, and which version the design has of the others."""
    kept, trees = kept.get("stamps") or {}, kept.get("trees") or {}
    base = lambda name: name.rsplit("/", 1)[-1]  # noqa: E731
    out = []
    for row in given:
        same = [name for name in kept if base(name) == base(row["name"])]
        out.append(dict(row, name=same[0]) if row["name"] not in kept and len(same) == 1 else row)
    there = {row["name"] for row in out}
    return out + [store.step_row(name, stamp, trees) for name, stamp in kept.items() if name not in there]


def compare(doc, read, at=None, tell=None):
    """What an update with these files would do; changes nothing. read: what look() or files.read() gave; at: a
    component of the import, when there are several; tell(text): before each part. Returns update.look()'s answer with
    "files" and "notes"; bring_up() takes it. Refused when there is nothing to compare with."""
    from . import update

    one = choose(doc, read, at)
    keeper = doc.getObject(one["store"])
    source, result, notes = laid_over(read, store.read(keeper))
    why = telling.why_nothing(result)
    if why:
        raise Refused(why)
    _read_ahead(source["steps"], result)
    found = update.look(doc, result, keeper, tell)
    found.update(files=source["files"], notes=notes, steps=source["steps"])
    return found


def bring_up(doc, found, choices=None, tell=None):
    """The update that compare() told about; the caller holds the undo step, and takes it back when this raises.
    choices: {telling.ident(change): "file" or "mine"}. Returns what update.apply() says."""
    from . import update

    known = {telling.ident(change): (change["key"], change["path"]) for change in found["changes"]}
    picked = {}
    for name, whose in (choices or {}).items():
        if name not in known or whose not in ("file", "mine"):
            open_ = [telling.ident(c) for c in found["changes"] if c["do"] == "conflict"]
            if open_:
                raise Refused(tr('There is nothing to choose at {name}. choices are {"<id>": "file" or "mine"}; ids: {ids}.',
                                 name="%r" % (name,), ids=", ".join(open_[:20])))  # fmt: skip
            raise Refused(tr('There is nothing to choose at {name}. choices are {"<id>": "file" or "mine"}: nothing was changed '
                             "on both sides.", name="%r" % (name,)))  # fmt: skip
        picked[known[name]] = whose
    return update.apply(doc, found["files"], found, picked, tell, undo=None)
