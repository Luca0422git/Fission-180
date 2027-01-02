# SPDX-License-Identifier: LGPL-2.1-or-later
"""Reading 3MF and OBJ files for INSERT > Insert Mesh (no FreeCAD, no Qt: numpy; unit tested,
test_mesh_files_core.py).

FreeCAD's 3MF reader keeps one copy of an object that stands on the plate several times, loses
the copies and the places inside an object made of components, brings in objects the file only
keeps, and turns a mirrored one inside out; its OBJ reader takes the first triangle of a face
with more than four corners (every cylinder's end out of Blender) and nothing at all of a file
that writes a fourth number after each point. So a 3MF is always read here, an OBJ when it has
something FreeCAD's reader does not take (obj_needs_care)."""

import os
import re
import zipfile
from xml.etree import ElementTree

import numpy as np

from . import mesh_core as core
from .i18n import tr

MAX_FACETS = 30000000  # a plate of more than this is refused (memory), not tried
DEEPEST = 32  # objects made of objects made of objects...


class FileError(ValueError):
    """The file does not hold what its ending promises."""


# ------------------------------------------------------------------------------------- 3MF
_MESH = re.compile(rb"<((?:[\w.-]+:)?)mesh\b[^>/]*>(.*?)</\1mesh\s*>", re.S)
_VERTEX = re.compile(
    rb"<(?:[\w.-]+:)?vertex\s+x\s*=\s*\"([^\"]*)\"\s+y\s*=\s*\"([^\"]*)\"\s+z\s*=\s*\"([^\"]*)\""
)
_TRIANGLE = re.compile(
    rb"<(?:[\w.-]+:)?triangle\s+v1\s*=\s*\"([^\"]*)\"\s+v2\s*=\s*\"([^\"]*)\"\s+v3\s*=\s*\"([^\"]*)\""
)
_VERTICES = re.compile(rb"<(?:[\w.-]+:)?vertex\s[^>]*>")
_TRIANGLES = re.compile(rb"<(?:[\w.-]+:)?triangle\s[^>]*>")
_COLOURS = ("basematerials", "colorgroup", "texture2dgroup", "color")


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _attribute(element, name):
    """An attribute, whatever namespace it is in (p:path)."""
    for key, value in element.attrib.items():
        if _local(key) == name:
            return value
    return None


def _numbers(block, quick, tags, names):
    """The numbers of every vertex or triangle of a mesh block as text, (n, 3)."""
    count = len(tags.findall(block))
    rows = quick.findall(block)
    if len(rows) != count:  # the attributes in another order, or in single quotes
        rows = []
        wanted = [re.compile(rb"\s" + n + rb"\s*=\s*[\"']([^\"']*)[\"']") for n in names]
        for tag in tags.findall(block):
            found = [w.search(tag) for w in wanted]
            if not all(found):
                raise FileError(tr("a point or triangle of the file is not complete"))
            rows.append(tuple(f.group(1) for f in found))
    return np.array(rows, dtype="S").reshape(-1, 3)


def _mesh_arrays(block):
    points = _numbers(block, _VERTEX, _VERTICES, (b"x", b"y", b"z")).astype(float)
    facets = _numbers(block, _TRIANGLE, _TRIANGLES, (b"v1", b"v2", b"v3")).astype(np.int64)
    if len(facets) and (facets.min() < 0 or facets.max() >= len(points)):
        raise FileError(tr("its triangles name points that are not in it"))
    return points, facets


class _Part:
    """One .model file of the 3MF: its objects, its build and its unit. The meshes are cut out
    before the XML is parsed (a million triangles are slow as XML)."""

    def __init__(self, data):
        if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            data = re.sub(rb"^\s*<\?xml[^>]*\?>", b"", data.decode("utf-16").encode("utf-8"))
        self.blocks = []

        def cut(match):
            self.blocks.append(match.group(2))
            return b"<fission180mesh/>"

        root = ElementTree.fromstring(_MESH.sub(cut, data))
        self.unit = root.attrib.get("unit", "millimeter")
        self.objects = {}
        self.items = []
        self.colours = False
        self.arrays = {}
        block = 0
        for element in root.iter():
            tag = _local(element.tag)
            if tag in _COLOURS:
                self.colours = True
            elif tag == "object":
                meshes, parts = [], []
                for child in element.iter():
                    name = _local(child.tag)
                    if name == "fission180mesh":
                        meshes.append(block)
                        block += 1
                    elif name == "component":
                        parts.append(_placed(child))
                self.objects[element.attrib.get("id")] = (meshes, parts)
            elif tag == "item":
                self.items.append(_placed(element))

    def mesh(self, block):
        found = self.arrays.get(block)
        if found is None:
            found = self.arrays[block] = _welded(*_mesh_arrays(self.blocks[block]))
        return found


def _placed(element):
    """(object id, the file it is in or None, its 4 x 3 transform) of an item or component."""
    matrix = None
    text = _attribute(element, "transform")
    if text:
        numbers = [float(x) for x in text.split()]
        if len(numbers) == 12:
            matrix = np.array(numbers).reshape(4, 3)
    path = _attribute(element, "path")
    return element.attrib.get("objectid"), path.lstrip("/") if path else None, matrix


def _welded(points, facets):
    """Points written once per triangle made one again (only when the mesh is open as it is)."""
    if len(facets) and _open_edges(facets):
        _same, first, back = np.unique(points, axis=0, return_index=True, return_inverse=True)
        joined = back.reshape(-1)[facets]
        if _open_edges(joined) < _open_edges(facets):
            return points[first], joined
    return points, facets


def _open_edges(facets):
    u, v = facets.reshape(-1), np.roll(facets, -1, axis=1).reshape(-1)
    key = np.minimum(u, v) * (int(facets.max()) + 1) + np.maximum(u, v)
    return int(np.count_nonzero(np.unique(key, return_counts=True)[1] == 1))


def _main_model(archive):
    """The name of the .model file the 3MF starts from."""
    names = archive.namelist()
    try:
        for element in ElementTree.fromstring(archive.read("_rels/.rels")).iter():
            if (element.attrib.get("Type") or "").endswith("/3dmodel"):
                target = element.attrib.get("Target", "").lstrip("/")
                if target in names:
                    return target
    except Exception:
        pass
    models = [n for n in names if n.lower().endswith(".model")]
    if not models:
        raise FileError(tr("it holds no 3D model"))
    return "3D/3dmodel.model" if "3D/3dmodel.model" in models else models[0]


def read_3mf(path):
    """(points, facets, facts) of a 3MF: everything on its plate, each copy where it stands,
    in the file's own numbers. facts: objects (how many stand there), colours, unit (the
    file's word for it)."""
    with zipfile.ZipFile(path) as archive:
        parts = {}

        def part(name):
            if name not in parts:
                parts[name] = _Part(archive.read(name))
            return parts[name]

        main = _main_model(archive)
        root = part(main)
        out_points, out_facets = [], []
        size = [0, 0]

        def place(where, number, matrices, depth):
            if depth > DEEPEST:
                raise FileError(tr("its objects are made of each other without an end"))
            if number not in part(where).objects:
                return
            meshes, components = part(where).objects[number]
            for block in meshes:
                points, facets = part(where).mesh(block)
                turned = 1.0
                for m in matrices:  # (the innermost first)
                    points = points @ m[:3] + m[3]
                    turned *= np.linalg.det(m[:3])
                if turned < 0:  # a mirrored copy: its faces keep facing out
                    facets = facets[:, ::-1]
                out_points.append(points)
                out_facets.append(facets + size[0])
                size[0] += len(points)
                size[1] += len(facets)
                if size[1] > MAX_FACETS:
                    raise FileError(tr("it holds more than {count} triangles", count="%d" % (MAX_FACETS),))
            for child, file_, matrix in components:
                inner = matrices if matrix is None else [matrix] + matrices
                place(file_ or where, child, inner, depth + 1)

        items = root.items
        if not items:  # (nothing on the plate: every object no other is made of)
            used = {c[0] for _m, cs in root.objects.values() for c in cs if c[1] is None}
            items = [(n, None, None) for n in root.objects if n not in used]
        for number, file_, matrix in items:
            place(file_ or main, number, [] if matrix is None else [matrix], 0)
        facts = {
            "objects": len(out_facets),
            "colours": any(p.colours for p in parts.values()),
            "unit": root.unit,
        }
    if not out_facets:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), facts
    points = np.concatenate(out_points)
    if facts["unit"] == "micron":  # (no Unit Type of Fusion's: turned into millimetres here)
        points, facts["unit"] = points * 1e-3, "millimeter"
    return points, np.concatenate(out_facets), facts


_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
    ' <Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
    ' <Default Extension="model" '
    'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
    "</Types>\n"
)
_RELATIONS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
    ' <Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n'
    "</Relationships>\n"
)
_AT_ONCE = 50000  # rows turned into text at a time
UNITS_3MF = ("micron", "millimeter", "centimeter", "inch", "foot", "meter")


def _quoted(text):
    """A text as an XML attribute (without the characters XML cannot hold at all)."""
    text = re.sub("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", str(text))
    text = " ".join(text.split())
    for sign, name in (("&", "&amp;"), ("<", "&lt;"), ('"', "&quot;")):
        text = text.replace(sign, name)
    return text


def _rows(form, table):
    for start in range(0, len(table), _AT_ONCE):
        part = table[start : start + _AT_ONCE]
        yield ((form * len(part)) % tuple(part.ravel().tolist())).encode("ascii")


def colour_word(colour, opacity=1.0):
    """(r, g, b) from 0 to 1 as 3MF writes it: two hex digits each after a #, the opacity
    after them when see-through."""
    parts = list(colour[:3]) + ([opacity] if opacity < 1.0 else [])
    return "#" + "".join("%02X" % int(round(255.0 * min(1.0, max(0.0, c)))) for c in parts)


def write_3mf(path, objects, unit="millimeter"):
    """Write a 3MF (core specification 1.3): one object for each of `objects`, a dict with
    "name", "points" (n, 3), "facets" (m, 3) and, when it has colours, "colours" [((r, g, b),
    opacity)] and "facet_colours" (m: which of them; None: the first for all). The colours are the
    core's base materials, which need no extension. The numbers have 9 digits: every 32-bit
    number comes back exactly (FreeCAD's writer keeps 6: a hundredth of a millimetre at 1 m)."""
    if unit not in UNITS_3MF:
        raise ValueError("no unit of a 3MF: %s" % unit)  # no-tr
    palette = []
    for thing in objects:
        for colour, opacity in thing.get("colours") or []:
            word = colour_word(colour, opacity)
            if word not in palette:
                palette.append(word)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as archive:
        archive.writestr("[Content_Types].xml", _TYPES)
        archive.writestr("_rels/.rels", _RELATIONS)
        with archive.open("3D/3dmodel.model", "w", force_zip64=True) as out:

            def say(text):
                out.write(text.encode("utf-8"))

            say(
                '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="%s" xml:lang="en-US" '
                'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
                ' <metadata name="Application">Fission 180</metadata>\n <resources>\n' % unit
            )
            first = 1
            if palette:
                first = 2
                say('  <basematerials id="1">\n')
                for word in palette:
                    say('   <base name="%s" displaycolor="%s"/>\n' % (word, word))
                say("  </basematerials>\n")
            for number, thing in enumerate(objects, start=first):
                colours = [palette.index(colour_word(*c)) for c in thing.get("colours") or []]
                say(
                    '  <object id="%d" type="model" name="%s"%s>\n   <mesh>\n    <vertices>\n'
                    % (
                        number,
                        _quoted(thing["name"]),
                        ' pid="1" pindex="%d"' % colours[0] if colours else "",  # no-tr
                    )
                )
                points = np.asarray(thing["points"], dtype=float)
                for text in _rows('     <vertex x="%.9g" y="%.9g" z="%.9g"/>\n', points + 0.0):
                    out.write(text)
                say("    </vertices>\n    <triangles>\n")
                facets = np.asarray(thing["facets"], dtype=np.int64)
                which = thing.get("facet_colours")
                if colours and which is not None:
                    each = np.asarray(colours, dtype=np.int64)[np.asarray(which, dtype=np.int64)]
                    table = np.column_stack((facets, each))
                    form = '     <triangle v1="%d" v2="%d" v3="%d" pid="1" p1="%d"/>\n'
                else:
                    table, form = facets, '     <triangle v1="%d" v2="%d" v3="%d"/>\n'
                for text in _rows(form, table):
                    out.write(text)
                say("    </triangles>\n   </mesh>\n  </object>\n")
            say(" </resources>\n <build>\n")
            for number in range(first, first + len(objects)):
                say('  <item objectid="%d"/>\n' % number)
            say(" </build>\n</model>\n")


# ------------------------------------------------------------------------------------- OBJ
_MANY_CORNERS = re.compile(rb"^[ \t]*f(?:[ \t]+[^\s#]+){5}", re.M)
_FOUR_NUMBERS = re.compile(rb"^[ \t]*v(?:[ \t]+[^\s#]+){4}[ \t]*\r?$", re.M)
_CONTINUED = re.compile(rb"\\\r?\n")


def obj_needs_care(data):
    """Whether an OBJ (bytes) has something FreeCAD's reader does not take: a face of more
    than four corners, points with a fourth number, a line continued on the next."""
    return bool(
        _MANY_CORNERS.search(data) or _FOUR_NUMBERS.search(data) or _CONTINUED.search(data)
    )


def read_obj(path):
    """(points, facets) of an OBJ, faces of any number of corners cut into triangles."""
    with open(path, "rb") as handle:
        data = handle.read()
    points, facets = [], []
    for line in _CONTINUED.sub(b" ", data).splitlines():
        words = line.split(b"#", 1)[0].split()
        if not words:
            continue
        if words[0] == b"v" and len(words) >= 4:
            points.append(tuple(float(w) for w in words[1:4]))
        elif words[0] == b"f" and len(words) >= 4:
            corners = []
            for word in words[1:]:
                n = int(word.split(b"/", 1)[0])
                n = n - 1 if n > 0 else len(points) + n
                if not 0 <= n < len(points):
                    raise FileError(tr("its faces name points that are not in it"))
                if not corners or corners[-1] != n:
                    corners.append(n)
            facets += cut_face(points, corners)
    if not facets:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    p = np.array(points, dtype=float)
    f = np.array(facets, dtype=np.int64)
    return _welded(p, f)


def cut_face(points, corners):
    """The triangles of one flat face (its corners' numbers, in order), wound like it."""
    if len(corners) > 1 and corners[0] == corners[-1]:
        corners = corners[:-1]
    count = len(corners)
    if count < 3:
        return []
    if count == 3:
        return [tuple(corners)]
    around = [points[i] for i in corners]
    normal = core.newell_normal(around)
    size = core.length(normal)
    if size <= 0:
        return [(corners[0], corners[k], corners[k + 1]) for k in range(1, count - 1)]
    u, v = core.plane_basis(normal)
    scale = size**-0.5  # (the cutting compares areas with a fixed small number)
    flat = [
        (x * scale, y * scale) for x, y in (core.to_2d(p, around[0], u, v) for p in around)
    ]
    turns = [core._turn(flat, k - 1, k, (k + 1) % count) for k in range(count)]
    if count == 4 and min(turns) > 0 or min(turns) > 1e-12:  # no corner points in: a fan
        return [(corners[0], corners[k], corners[k + 1]) for k in range(1, count - 1)]
    return [tuple(corners[k] for k in t) for t in core.triangulate_polygon_2d(flat)]


def cut_polygons(points, counts, corners):
    """The triangles of many faces (FBX, USD): `counts` corners each, their numbers one after
    the other in `corners`. Triangles and convex four-cornered faces at once, the others one by
    one (cut_face)."""
    points = np.asarray(points, dtype=float).reshape(-1, 3)
    counts = np.asarray(counts, dtype=np.int64)
    corners = np.asarray(corners, dtype=np.int64)
    if not len(counts):
        return np.zeros((0, 3), dtype=np.int64)
    if counts.min() < 0 or counts.sum() != len(corners):
        raise FileError(tr("its faces do not add up to its list of corners"))
    if len(corners) and (corners.min() < 0 or corners.max() >= len(points)):
        raise FileError(tr("its faces name points that are not in it"))
    start = np.concatenate([[0], np.cumsum(counts)[:-1]])
    order, found = [], []
    three = np.nonzero(counts == 3)[0]
    if len(three):
        order.append(three)
        found.append(corners[start[three][:, None] + np.arange(3)])
    slow = [np.nonzero(counts > 4)[0]]
    four = np.nonzero(counts == 4)[0]
    if len(four):
        quad = corners[start[four][:, None] + np.arange(4)]
        p = points[quad]
        n1 = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        n2 = np.cross(p[:, 2] - p[:, 0], p[:, 3] - p[:, 0])
        fine = np.einsum("ij,ij->i", n1, n2) > 0
        for pick in ([0, 1, 2], [0, 2, 3]):
            order.append(four[fine])
            found.append(quad[fine][:, pick])
        slow.append(four[~fine])
    late, late_order = [], []
    listed = points.tolist() if sum(len(s) for s in slow) else None
    for face in np.concatenate(slow).tolist():
        names = corners[start[face] : start[face] + counts[face]].tolist()
        for triangle in cut_face(listed, names):
            late.append(triangle)
            late_order.append(face)
    if late:
        order.append(np.array(late_order, dtype=np.int64))
        found.append(np.array(late, dtype=np.int64))
    if not found:
        return np.zeros((0, 3), dtype=np.int64)
    return np.concatenate(found)[np.argsort(np.concatenate(order), kind="stable")]


def moved(points, facets, matrix):
    """Points (n, 3) through a 4 x 4 matrix (columns on the right, as numpy multiplies), the
    triangles turned round when it mirrors, so that they keep facing out."""
    points = np.asarray(points, dtype=float) @ matrix[:3, :3].T + matrix[:3, 3]
    if np.linalg.det(matrix[:3, :3]) < 0:
        facets = facets[:, ::-1]
    return points, facets


# the units Insert Mesh knows, in metres
METRES = {"Millimeter": 0.001, "Centimeter": 0.01, "Meter": 1.0, "Inch": 0.0254, "Foot": 0.3048}


def unit_named(metres):
    """(Unit Type, factor) of a file that says how long its unit is: the factor turns its numbers
    into that Unit Type (1 for a unit Insert Mesh has; another one becomes millimetres)."""
    metres = float(metres)
    if not 0 < metres < float("inf"):
        raise FileError(tr("it says its unit is {metres} metres long", metres="%r" % (metres),))
    for name, size in METRES.items():
        if abs(metres / size - 1.0) < 1e-6:
            return name, 1.0
    return "Millimeter", metres / 0.001


def is_3mf(path):
    return os.path.splitext(path or "")[1].lower() == ".3mf"


# ------------------------------------------------------------------------------------- PLY
_PLY_TYPES = {
    "char": "i1",
    "int8": "i1",
    "uchar": "u1",
    "uint8": "u1",
    "short": "i2",
    "int16": "i2",
    "ushort": "u2",
    "uint16": "u2",
    "int": "i4",
    "int32": "i4",
    "uint": "u4",
    "uint32": "u4",
    "float": "f4",
    "float32": "f4",
    "double": "f8",
    "float64": "f8",
}


def _ply_header(data):
    """("ascii" or "<" or ">", [[name, count, [(property, type, count type or None)]]], where
    the numbers start)."""
    end = re.search(rb"(?:^|\n)end_header[ \t]*\r?\n", data[:1000000])
    if not data.startswith(b"ply") or end is None:
        raise FileError(tr("it is not a PLY file"))
    order, elements = None, []
    for line in data[: end.start()].decode("latin-1").splitlines():
        words = line.split()
        if words[:1] == ["format"] and len(words) > 1:
            order = {"ascii": "ascii", "binary_little_endian": "<", "binary_big_endian": ">"}.get(
                words[1]
            )
        elif words[:1] == ["element"] and len(words) > 2:
            elements.append([words[1], int(words[2]), []])
        elif words[:1] == ["property"] and elements and len(words) > 2:
            kinds = [_PLY_TYPES.get(w) for w in words[1:-1] if w != "list"]
            if None in kinds or len(kinds) != (2 if words[1] == "list" else 1):
                raise FileError(tr("its header names a kind of number that is not known"))
            elements[-1][2].append((words[-1], kinds[-1], kinds[0] if words[1] == "list" else None))
    if order is None:
        raise FileError(tr("its header does not say how the numbers are written"))
    return order, elements, end.end()


def _ply_lists(data, at, count, properties, order):
    """The corner lists of `count` binary faces from byte `at`: ([rows], the byte after)."""
    wanted = [n for n, _t, c in properties if c] and next(
        (n for n, _t, c in properties if c and n in ("vertex_indices", "vertex_index")), None
    )
    # all faces with as many corners as the first (nearly every file): read in one go
    fields, spot = [], at
    for name, kind, counted in properties:
        if counted:
            many = int(np.frombuffer(data, order + counted, 1, spot)[0])
            fields += [("n_" + name, order + counted), (name, order + kind, (many,))]
            spot += np.dtype(counted).itemsize + many * np.dtype(kind).itemsize
        else:
            fields.append((name, order + kind))
            spot += np.dtype(kind).itemsize
    row = np.dtype(fields)
    if at + count * row.itemsize <= len(data):
        table = np.frombuffer(data, row, count, at)
        even = all(
            (table["n_" + n] == row[n].shape[0]).all() for n, _t, counted in properties if counted
        )
        if even:
            if wanted is None:
                return [], at + count * row.itemsize
            return [np.asarray(table[wanted], dtype=np.int64)], at + count * row.itemsize
    rows = []
    for _ in range(count):
        for name, kind, counted in properties:
            many = 1
            if counted:
                many = int(np.frombuffer(data, order + counted, 1, at)[0])
                at += np.dtype(counted).itemsize
            if name == wanted:
                rows.append(np.frombuffer(data, order + kind, many, at).astype(np.int64)[None, :])
            at += many * np.dtype(kind).itemsize
    return rows, at


def read_ply(path):
    """(points, facets) of a PLY file, what 3D scanners write: numbers as text or binary, faces
    of any number of corners; colours and normals are passed over."""
    with open(path, "rb") as handle:
        data = handle.read()
    order, elements, at = _ply_header(data)
    points, rows = None, []
    lines = data[at:].split(b"\n") if order == "ascii" else None
    line = 0
    try:
        for name, count, properties in elements:
            names = [n for n, _t, _c in properties]
            if name == "vertex" and any(c for _n, _t, c in properties):
                raise FileError(tr("its points are written in a way that is not known"))
            if order == "ascii":
                block = lines[line : line + count]
                line += count
                if name == "vertex":
                    table = np.array(b" ".join(block).split(), dtype=float)
                    table = table.reshape(count, len(names))
                    points = table[:, [names.index(a) for a in "xyz"]]
                elif name == "face" and count:
                    first = 0  # numbers before the corner list
                    for n, _t, c in properties:
                        if c:
                            break
                        first += 1
                    by_size = {}
                    for text in block:
                        words = text.split()
                        many = int(words[first])
                        by_size.setdefault(many, []).append(words[first + 1 : first + 1 + many])
                    rows = [np.array(r, dtype=np.int64) for r in by_size.values()]
            elif any(c for _n, _t, c in properties):
                found, at = _ply_lists(data, at, count, properties, order) if count else ([], at)
                if name == "face":
                    rows = found
            else:
                row = np.dtype([(n, order + t) for n, t, _c in properties])
                if name == "vertex":
                    table = np.frombuffer(data, row, count, at)
                    points = np.column_stack([table[a].astype(float) for a in "xyz"])
                at += count * row.itemsize
    except (ValueError, IndexError, KeyError) as exc:
        raise FileError(tr("it stops early or a number in it cannot be read")) from exc
    if points is None or not len(points):
        raise FileError(tr("it holds no points"))
    facets = []
    for block in rows:
        if len(block) and (block.min() < 0 or block.max() >= len(points)):
            raise FileError(tr("its faces name points that are not in it"))
        if block.shape[1] == 3:
            facets.append(block)
        elif block.shape[1] > 3:
            for face in block:
                facets.append(np.array(cut_face(points, face.tolist()), np.int64).reshape(-1, 3))
    if not facets:
        raise FileError(
            tr("it holds only points, no triangles: make a mesh of them in the scanner's own "
            "program first")
        )
    return _welded(points, np.vstack(facets))
