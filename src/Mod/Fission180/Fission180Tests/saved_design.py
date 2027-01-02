# SPDX-License-Identifier: LGPL-2.1-or-later
"""Two saved designs (.FCStd) compared as files: every name, label, value, expression and note in them, without
what no two savings share (dates, ids). Plain Python; for the checks that a design made in one language is the
same file in any other."""

import hashlib
import json
import os
import re
import zipfile

# what differs between two savings of the same design in one language
_NEVER_THE_SAME = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
    r"|\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:Z|[+-]\d\d:?\d\d)?"
    r"|(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [ \d]\d \d\d:\d\d:\d\d \d{4}"
    r"|\b[0-9a-f]{40}\b|(?<=\"size\": )\d+"  # (a kept version's file)
    r"|/tmp/tmp\.?\w+"  # (the test's own profile)
    r"|(?<=&quot;: )1[6-9]\d{8}(?:\.\d+)?\b"  # (seconds since 1970)
    r"|(?<=[\"; ])[0-9a-f]{12}(?=[\"&])",
    re.I,
)
# the pseudo language's brackets (i18n.pseudo): in a file they are a translated word that got out
PSEUDO = re.compile("\\[[^\\[\\]]{0,300}\u00b7+\\]|\\\\u00b7\\]")


# the solids themselves and FreeCAD's names of their faces and edges: OpenCASCADE takes a shell's or a sheet's faces
# in another order at each start, so two savings in one language differ too (compare the volumes and counts)
_GEOMETRY = (".brp", ".bin", ".Map.txt", ".Table.txt")
_ID = re.compile(r'(<Object type="[^"]*" name="[^"]*" id=")(\d+)"')
_RANK = re.compile(r'(<Property name="Fission180Rank"[^>]*>\s*<Float value=")([\d.]+)')
_IDS = re.compile(r"(?<=&quot;ids&quot;: )\{[^{}]*\}")  # (a storyboard's components)
# (what is in a sketch gets its number as it is made or read again: as often as the previews ran. Constraints go by the place.)
_IN_SKETCH = re.compile(r'(<Geometry type="[^"]*" id=")\d+("[^>]*>\s*<GeoExtensions [^>]*>\s*<GeoExtension type="Sketcher::SketchGeometryExtension" id=")\d+')
_ELEMENT = re.compile(r'(?<=shadow=")[^"]*|(?<=shadowed=")[^"]*|;[^"\s&]*;:H[^"\s&]*')


# what only the window saves, in the order its threads were done: each view's entry, each object's dependencies
_VIEW = re.compile(r"[ \t]*<ViewProvider name=.*?</ViewProvider>\n", re.S)
_DEPS = re.compile(r'[ \t]*<ObjectDeps [^>/]*(?:/>|>.*?</ObjectDeps>)\n', re.S)
# (after Undo: each object, its data)
_OBJECTS = (_DEPS, re.compile(r"[ \t]*<Object type=[^>]*/>\n"), re.compile(r"[ \t]*<Object name=.*?</Object>\n", re.S))
_STATUS = re.compile(r' status="(\d+)"')  # (its first bit: not worked out again yet)
_PASSING = re.compile(r' Touched="1"| treeRank="-?\d+"| expanded="\d"')
# (which folders stood open in FreeCAD's tree: two runs in one language differ when the computer is busy)
_OPEN = re.compile(r'[ \t]*<Expand +count="\d+">.*?\n    </Expand>\n', re.S)


def _in_order(text, block):
    """The blocks of a text sorted (they stand together), its other lines as they are."""
    blocks = block.findall(text)
    at = text.find(blocks[0]) if blocks else 0
    return text[:at] + "".join(sorted(blocks)) + block.sub("", text[at:])


def _text(data):
    try:
        return plain(data.decode("utf-8"))
    except UnicodeDecodeError:
        return data


def parts(path):
    """{name in the file: its text, or its bytes}, without the solids; dates and ids taken out. FreeCAD numbers
    a design's objects from a random number on: they are counted from the first one here."""
    found = {}
    with zipfile.ZipFile(path) as pack:
        for name in pack.namelist():
            if not name.endswith(_GEOMETRY):
                found[name] = _text(pack.read(name))
    ids = [int(n) for _, n in _ID.findall(found.get("Document.xml", ""))]
    first = min(ids, default=0)
    for name, text in found.items():
        if isinstance(text, str):
            text = _ID.sub(lambda m: '%s%d"' % (m.group(1), int(m.group(2)) - first), text)
            text = _RANK.sub(lambda m: "%s%.3f" % (m.group(1), float(m.group(2)) - (first if float(m.group(2)) >= first else 0)), text)
            text = _IDS.sub(lambda m: re.sub(r": (\d+)", lambda n: ": %d" % (int(n.group(1)) - first), m.group()), text)
            text = _STATUS.sub(lambda m: ' status="%d"' % (int(m.group(1)) & ~1) if int(m.group(1)) > 1 else "", _PASSING.sub("", text))
            found[name] = _ELEMENT.sub("*", _IN_SKETCH.sub(r"\1*\2*", text))
    if "GuiDocument.xml" in found:
        # (its colours are files numbered in that order: what is in one stands where its name was)
        beside = {n: found.pop(n) for n in list(found) if "/" not in n and "." not in n}

        def inside(hit):
            data = beside.get(hit.group(1))
            data = data.encode("utf-8") if isinstance(data, str) else data
            return hit.group() if data is None else 'file="%s"' % hashlib.md5(data).hexdigest()

        found["GuiDocument.xml"] = _in_order(re.sub(r'file="([^"]*)"', inside, _OPEN.sub("", found["GuiDocument.xml"], 1)), _VIEW)
        for block in _OBJECTS:
            found["Document.xml"] = _in_order(found["Document.xml"], block)
    return found


def plain(text):
    """A text without dates and ids."""
    return _NEVER_THE_SAME.sub("*", text)


_PLACE = re.compile(r"(?<![\d.])\d+(?=[,;])|\d{7}[PD] *\d+$", re.M)


def _iges(data):
    """An IGES file with its entries in one order: OpenCASCADE writes the bodies' names in another one at each start.
    (Every entry says where others stand: those places go; sizes have a point.)"""
    return "\n".join(sorted(_PLACE.sub("*", _text(data)).split("\n")))


_ENTITY = re.compile(r"^#(\d+) ?= ?(.*?);$", re.M | re.S)
_REF = re.compile(r"#(\d+)")


def _step(data):
    """A STEP file with its colours in one order: OpenCASCADE writes them in another one at each start, numbered as they come.
    Each coloured face or body is one line here, with its colour; what stands before the colours stays as it is."""
    text = _text(data)
    entities = {int(n): re.sub(r"\s+", " ", said) for n, said in _ENTITY.findall(text)}
    styled = [n for n, said in entities.items() if said.startswith("STYLED_ITEM")]
    if not styled:
        return text
    first = min(styled)

    def whole(said):
        return _REF.sub(lambda m: whole(entities.get(int(m.group(1)), "")) if int(m.group(1)) >= first else m.group(), said)

    lists = [n for n, said in entities.items() if said.startswith("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION")]
    before = ["#%d = %s" % (n, said) for n, said in entities.items() if n < first and n not in lists]
    return "\n".join(before + sorted(whole(entities[n]) for n in styled))


def folders(ours, base):
    """How the files in one folder (STEP, STL, DXF, G-code ...) differ from the same ones in another. Not the
    setup sheet (.html): people read it, so it is in the window's language."""
    found = []
    for name in sorted(set(os.listdir(ours)) ^ set(os.listdir(base))):
        found.append("%s is not in both folders" % name)
    for name in sorted(set(os.listdir(ours)) & set(os.listdir(base))):
        one, other = os.path.join(ours, name), os.path.join(base, name)
        if os.path.isdir(one):  # (a design's kept versions)
            found += ["%s/%s" % (name, p) for p in folders(one, other)]
        elif name.endswith(".FCStd"):
            found += ["%s: %s" % (name, p) for p in differences(one, other)]
        elif name.endswith(".html"):
            continue
        elif zipfile.is_zipfile(one):
            found += ["%s: %s" % (name, p) for p in _texts_differ(parts(one), parts(other))]
        else:
            with open(one, "rb") as a, open(other, "rb") as b:
                read = {".igs": _iges, ".step": _step}.get(os.path.splitext(name)[1], _text)
                found += _texts_differ({name: read(a.read())}, {name: read(b.read())})
    return found


_NUMBER = re.compile(r"-?\d+\.\d+(?:e[+-]?\d+)?", re.I)


def _same(a, b):
    """Two lines that say the same: numbers may differ by what a solver leaves (0.0000000000000009)."""
    if a == b:
        return True
    ours, theirs = _NUMBER.findall(a), _NUMBER.findall(b)
    return (
        len(ours) == len(theirs)
        and _NUMBER.sub("#", a) == _NUMBER.sub("#", b)
        and all(abs(float(x) - float(y)) <= 1e-6 * max(1.0, abs(float(y))) for x, y in zip(ours, theirs))
    )


def differences(path, base, most=4):
    """What the design at `path` says otherwise than the one at `base`, as sentences."""
    ours = parts(path)
    return _texts_differ(ours, parts(base), most) + translated(path, ours)


def _texts_differ(ours, theirs, most=4):
    found = []
    for name in sorted(set(ours) ^ set(theirs)):
        found.append("%s is only in %s" % (name, "it" if name in ours else "the other one"))
    for name in sorted(set(ours) & set(theirs)):
        a, b = ours[name], theirs[name]
        if a == b:
            continue
        if isinstance(a, bytes) or isinstance(b, bytes):
            found.append("%s differs" % name)
            continue
        a, b = a.split("\n"), b.split("\n")
        if len(a) != len(b):
            found.append("%s has %d lines, not %d" % (name, len(a), len(b)))
        rows = [(i, x, y) for i, (x, y) in enumerate(zip(a, b)) if not _same(x, y)]
        for number, x, y in rows[:most]:
            at = max(0, len(os.path.commonprefix([x, y])) - 60)
            found.append("%s line %d: %s, not %s" % (name, number + 1, x[at : at + 150].strip(), y[at : at + 150].strip()))
    return found


def keep(doc, path):
    """A design as it is now, in a file of its own, with the sizes of its bodies beside it (.json)."""
    from .golden import runner

    doc.saveCopy(path)
    sizes = {n: [round(s["volume"], 5), s["faces"], s["edges"]] for n, s in runner.sizes(doc).items()}
    with open(path[:-6] + ".json", "w", encoding="utf-8") as stream:
        json.dump({"name": doc.Name, "label": doc.Label, "sizes": sizes}, stream, indent=1, sort_keys=True)


def translated(path, found=None):
    """The words of the pseudo language in a saved design (there must be none)."""
    out = []
    for name, text in (found or parts(path)).items():
        if isinstance(text, str):
            out += ["%s holds the translated %s" % (name, w) for w in sorted(set(PSEUDO.findall(text)))[:4]]
    return out


def same_designs(ours, base):
    """How the designs a program kept (keep(), a folder for each scenario) differ from another's."""
    found, count = [], 0
    for folder in sorted(set(os.listdir(ours)) | set(os.listdir(base))):
        one, other = os.path.join(ours, folder), os.path.join(base, folder)
        if not (os.path.isdir(one) and os.path.isdir(other)):
            found.append("%s: only one of the two kept its designs" % folder)
            continue
        count += sum(1 for name in os.listdir(one) if name.endswith(".FCStd"))
        found += ["%s %s" % (folder, p) for p in folders(one, other)]
    return found, count


if __name__ == "__main__":
    import sys

    problems, designs = same_designs(sys.argv[1], sys.argv[2])
    for line in problems:
        print("[Fission 180] languages FAIL %s" % line[:600])
    print("[Fission 180] languages summary: %d designs compared, %d problems" % (designs, len(problems)))
    sys.exit(0 if designs and not problems else 1)
