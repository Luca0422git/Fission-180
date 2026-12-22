# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a face of the part was made by: "Sketch1.g4/GXTR", the side of the extrude that came from
the sketch's fourth curve; "Sketch1.g4/GXTR/GTHK", the inside of that wall after a Shell.

FreeCAD's names of edges and corners do not survive every edit (its shortened names get mixed up
when a sketch's corners are renamed), but the history of a face back to the sketch curve that
made it mostly does. An edge is then what lies between two such faces, however far it moved and
however much it grew: the way Fusion keeps a fillet on "its" edge. refind.py asks for it before it
compares places and sizes.

Only what can be told without doubt has an origin: a face whose history ends at a sketch's curve.
A face from an import, one whose name was mixed up: "" (looked for by place and size, as
always). No GUI code.
"""

import re

_CURVE = re.compile(r"^g(\d+);SKT$")
_CODE = re.compile(r"^#([0-9a-f]+)(?::([0-9a-f]+))?$")
_TAG = re.compile(r";:H(-?)([0-9a-f]*)(?::([0-9a-f]+))?,([A-Z])$")
# "": taken over as it was; ;:M;CUT: trimmed; ;_2 a pattern's second copy
_SAME = re.compile(r"^(;:M\d*;[A-Z0-9]+)?(;_\d+)?$")
_COPY = re.compile(r";_(\d+)$")
# ;:G;XTR the side of an extrude, ;:G0;XTR its end, ;FAC its start, ;:U;XTR an edge of its end...
_MADE = re.compile(r"^;(?::([A-Z]\d*)(?:#[0-9a-f]+)?;)?([A-Z0-9]+)")
LONGEST = 400  # steps back at most


class Tails:
    """What was read of the names in one recompute: the faces of 150 steps in a row share all but
    the newest part of their names, and each was read back to its sketch (400 steps: 1.5 s).
    It holds the codes it read (FreeCAD gives the number of a code nobody holds to another)."""

    def __init__(self):
        self._of = []  # [(hasher, {code: (steps from there back, the name it began with, reads)})]
        self.held = []

    def of(self, hasher):
        for one, known in self._of:
            if one.isSame(hasher):
                return known
        self._of.append((hasher, {}))
        return self._of[-1][1]


_tails = {}  # document name -> Tails, while it recomputes


def recomputed(doc_name):
    """The recompute is over (picks.py): the next one reads the names again."""
    _tails.pop(doc_name, None)


def history(shape, name, tails=None):
    """[(id of the object, what it did, "F" | "E" | "V")] of element `name`, newest first, and the
    name it began with ("g4;SKT": a sketch's curve 4), or ([], "") when it cannot be told.

    Read from the element's name here: FreeCAD's getElementHistory goes round for ever on a name
    that was mixed up (13 GB of memory, then the system killed FreeCAD; found by the golden
    models, 2026-12-22): do not call it.

    `tails`: Tails, to read what several names share once."""
    hasher = shape.Hasher
    text = shape.getElementMappedName(name)
    if hasher is None or not isinstance(text, str):
        return [], ""
    known = tails.of(hasher) if tails is not None else {}
    steps, seen = [], {}  # seen: code -> (steps, reads) before it
    for reads in range(LONGEST):
        code = _CODE.match(text)
        if code is not None:
            if text in seen:
                return [], ""
            tail = known.get(text)
            if tail is not None:
                if reads + tail[2] > LONGEST:
                    return [], ""
                steps += tail[0]
                _keep(known, seen, steps, tail[1], reads + tail[2])
                return steps, tail[1]
            seen[text] = (len(steps), reads)
            data = hasher.getID(int(code.group(1), 16), int(code.group(2) or "0", 16))
            if data is None or data.IsHashed or data.IsBinary:
                return [], ""
            if tails is not None:
                tails.held.append(data)
            text = data.Data
            continue
        tag = _TAG.search(text)
        if tag is None:
            _keep(known, seen, steps, text, reads + 1)
            return steps, text
        begin = tag.start() - int(tag.group(3) or "0", 16)
        if begin < 0:
            return [], ""
        did = text[begin : tag.start()]
        inside = did.rfind(";:H")
        if inside >= 0:  # (an older step's tag among it: only what follows is this step's)
            after = did.find(";", inside + 1)
            begin = tag.start() if after < 0 else begin + after
            did = text[begin : tag.start()]
        steps.append((int(tag.group(2) or "0", 16), did, tag.group(4)))
        text = text[:begin]
    return [], ""


def _keep(known, seen, steps, began, reads):
    for code, (before, read) in seen.items():
        known[code] = (steps[before:], began, reads - read)


def origin(owner, name, sketches):
    """The origin of face `name` of `owner`'s shape, or "". `sketches`: {ID: name} of the design's
    sketches (sketches_of)."""
    doc = owner.Document
    tails = _tails.setdefault(doc.Name, Tails()) if doc.Recomputing else None
    steps, curve = history(owner.Shape, name, tails)
    found = _CURVE.match(curve)
    sketch = sketches.get(steps[-1][0]) if steps else None
    if found is None or sketch is None:
        return ""
    made = []
    for i, (_tag, did, kind) in enumerate(steps):
        older = steps[i + 1][2] if i + 1 < len(steps) else kind
        if _SAME.match(did):
            if older != kind:
                return ""  # (a mixed-up name: a step that only trims a face leaves it a face)
            copy = _COPY.search(did)
            if copy is not None:
                made.append("copy" + copy.group(1))
            continue
        op = _MADE.search(did)
        if op is None:
            return ""
        made.append((op.group(1) or "") + op.group(2))
    return "/".join(["%s.g%s" % (sketch, found.group(1))] + made[::-1])


def sketches_of(doc):
    return {o.ID: o.Name for o in doc.Objects if o.TypeId == "Sketcher::SketchObject"}
