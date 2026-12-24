# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a design keeps of each Partdown import, in a hidden object of its own (no Qt).

An update compares with it: the files as they were, the names that their parameters got, the lines that the last update
could not bring in or take out, and which objects of the design the import made. A design can hold several imports, also
the same one twice: the marks on the objects ("lid.part#rim") are the same then, so each import knows its own objects by
the number FreeCAD gave them (a copy that somebody makes of one has the mark too, but another number)."""

import json
import zlib
from base64 import b64decode, b64encode

from .. import log

STORE = "Fission180PartdownStore"
KEY = "Fission180Partdown"  # on each object an import made: the line it came from ("lid.part#rim")
WHOLE = "#design"  # the mark of the component that holds an inserted design of several parts


def stores(doc):
    """The objects that keep an import, the oldest first."""
    return [o for o in doc.Objects if o.Name.startswith(STORE) and "Files" in o.PropertiesList]


def read(obj):
    """What write() was given, or None: {"main", "title", "files": {name: text},
    "names": {part: {own name: [Fission's name, unit]}},
    "waiting": [{"thing", "word", "key", "after", "line"}]: where the design is not as the files say: the line that it
    has instead (None: it has none), "never": [the marks of lines that could not be made],
    "ids": the numbers of all objects the import made,
    "was": {part: its title, colour and material}, "forms": {mark: now.form()},
    "stamps": {name of a STEP file: files.stamp()}, "trees": {the same: step_parts.tree()} of those used part by part}."""
    try:
        return json.loads(zlib.decompress(b64decode(obj.Files)).decode("utf-8")) if obj is not None else None
    except Exception as exc:
        log("the kept Partdown files cannot be read: %s" % exc)
        return None


def step_row(name, stamp, trees):
    """A STEP file that the design was made of, for the plan of what is in it: the file itself is not kept."""
    return dict({"name": name, "stamp": stamp}, **({"tree": trees[name]} if name in trees else {}))


def write(doc, told, obj=None):
    """Keeps `told` in `obj` (None: in a new object). Returns the object."""
    from .. import bodies

    if obj is None:
        obj = doc.addObject("App::FeaturePython", STORE)
    obj.Label = "Partdown files"
    bodies.add_prop(obj, "App::PropertyString", "Files", "Fission180")
    bodies.hide_from_timeline(obj)
    obj.Files = b64encode(zlib.compress(json.dumps(told).encode("utf-8"), 9)).decode("ascii")
    try:
        if obj.ViewObject is not None:
            obj.ViewObject.ShowInTree = False
    except Exception:
        pass
    obj.purgeTouched()  # (written after the last recompute; there is nothing to compute in it, and the next Undo asks)
    return obj


def names_of(names):
    """{part: {own name: [Fission's name, unit]}} of {part: build.Names}."""
    return {part: {own: [new, known.units[own]] for own, new in known.rename.items()} for part, known in names.items()}


def runs(ids):
    """[[first, how many]] of a set of numbers."""
    out = []
    for i in sorted(ids):
        if out and i == out[-1][0] + out[-1][1]:
            out[-1][1] += 1
        else:
            out.append([i, 1])
    return out


def ids_of(told):
    return {first + k for first, many in told.get("ids", ()) for k in range(many)}


def marked(doc, ids=None):
    """[(mark, object)] of what imports made; ids: only of these objects."""
    out = []
    for obj in doc.Objects:
        key = getattr(obj, KEY, "")
        if key and (ids is None or obj.ID in ids):
            out.append((key, obj))
    return out


def by_key(doc, ids=None):
    """{mark: the first object that has it}. (A design of one part marks its component and its body: the body.)"""
    out = {}
    for key, obj in marked(doc, ids):
        if key not in out or (obj.TypeId == "PartDesign::Body" and out[key].TypeId == "App::Part"):
            out[key] = obj
    return out
