# SPDX-License-Identifier: LGPL-2.1-or-later
"""FBX files, read and written (Fusion's Export > FBX, and an FBX uploaded and opened there). No
FreeCAD, no Qt, no Autodesk library: numpy and zlib. Unit tested (test_fbx_core.py).

Autodesk does not publish the format. What is used here is the open description of its binary
form (Blender's "FBX binary file format specification", 2013) and of the text form's nodes,
which name themselves. A file is a tree of named nodes; "Objects" holds the models (places) and
the geometries (points and polygons), "Connections" says which belongs to which,
"GlobalSettings" the unit (UnitScaleFactor: centimetres) and which way is up.

    write_fbx(path, parts, name, unit)   parts as export.usd_parts makes them (mm, Z up)
    read_fbx(path)                       (points, facets, facts), Z up, in facts["unit"]
"""

import math
import re
import struct
import zlib

import numpy as np

from . import mesh_files_core as files
from .mesh_files_core import FileError
from .i18n import tr

MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
VERSION = 7400
DEEPEST = 128
TICKS = 46186158000  # FBX counts time in these; nothing here moves
# the fixed ends every program writes: readers other than Autodesk's do not look at them
FILE_ID = bytes.fromhex("28b32aebb624ccc2bfc8b02aa92bfcf1")
FILE_TIME = "1970-01-01 10:00:00:000"
FOOT_ID = bytes.fromhex("fabcab09d0c8d466b176fb831cf7267e")
FOOT_END = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")


class Node:
    """A named node: its values and the nodes in it."""

    __slots__ = ("name", "values", "nodes")

    def __init__(self, name, values=(), nodes=()):
        self.name = name
        self.values = list(values)
        self.nodes = list(nodes)

    def first(self, name):
        for node in self.nodes:
            if node.name == name:
                return node
        return None

    def every(self, name):
        return [node for node in self.nodes if node.name == name]

    def value(self, name, default=None):
        node = self.first(name)
        return node.values[0] if node is not None and node.values else default


# ------------------------------------------------------------------------------------ writing
class _Long(int):
    """An integer written with 64 bits (an object's number)."""


def _packed(value):
    if isinstance(value, bool):
        return b"C" + struct.pack("<?", value)
    if isinstance(value, _Long):
        return b"L" + struct.pack("<q", value)
    if isinstance(value, int):
        return b"I" + struct.pack("<i", value)
    if isinstance(value, float):
        return b"D" + struct.pack("<d", value)
    if isinstance(value, bytes):
        return b"R" + struct.pack("<I", len(value)) + value
    if isinstance(value, str):
        raw = value.encode("utf-8")
        return b"S" + struct.pack("<I", len(raw)) + raw
    code = {"f": b"d", "i": b"i"}[value.dtype.kind]
    raw = value.astype("<f8" if code == b"d" else "<i4").tobytes()
    small = zlib.compress(raw, 1)
    return code + struct.pack("<III", len(value), 1, len(small)) + small


def _node_bytes(node, offset):
    """The bytes of a node that starts at `offset` in the file."""
    name = node.name.encode("ascii")
    values = b"".join(_packed(v) for v in node.values)
    out = bytearray(13) + name + values
    if node.nodes or not node.values:
        for child in node.nodes:
            out += _node_bytes(child, offset + len(out))
        out += b"\0" * 13
    head = struct.pack("<IIIB", offset + len(out), len(node.values), len(values), len(name))
    out[:13] = head
    return bytes(out)


def _property(name, kind, label, *values):
    return Node("P", [name, kind, label, "A" if kind[:3] in ("Lcl", "Col") else "", *values])


def _named(name, kind):
    """An object's name in the binary form: name, two bytes, what it is."""
    return name.replace("\x00", " ") + "\x00\x01" + kind


def file_bytes(parts, name="Design", unit="Millimeter"):
    """The bytes of an FBX of the parts ([{"name", "points" (mm, Z up), "triangles", "color",
    "opacity"}]), its numbers in `unit`. Raises FileError when there is nothing to write."""
    parts = [p for p in parts if len(p.get("points", ())) and len(p.get("triangles", ()))]
    if not parts:
        raise FileError(tr("There is nothing to export: no body has a surface yet."))
    metres = files.METRES[unit]
    numbers = iter(range(1000001, 10**9))
    objects, links = [], []
    looks = {}
    for part in parts:
        points = np.asarray(part["points"], dtype=float) * (0.001 / metres)
        facets = np.asarray(part["triangles"], dtype=np.int64)
        if facets.min() < 0 or facets.max() >= len(points):
            raise FileError(tr("{body}: a triangle names a point that is not there.", body=part["name"]))
        corners = facets.copy()
        corners[:, 2] = -corners[:, 2] - 1  # (the last corner of a face is written so)
        a, b, c = (points[facets[:, k]] for k in range(3))
        normals = np.cross(b - a, c - a)
        size = np.linalg.norm(normals, axis=1)
        normals = normals / np.where(size > 0, size, 1.0)[:, None]
        color = tuple(float(v) for v in (part.get("color") or (0.8, 0.8, 0.8))[:3])
        opacity = float(part.get("opacity", 1.0))
        look = tuple(round(v, 4) for v in color + (opacity,))
        shape, model = _Long(next(numbers)), _Long(next(numbers))
        if look not in looks:
            looks[look] = _Long(next(numbers))
        label = str(part.get("name") or "Body")  # no-tr
        objects.append(
            Node(
                "Geometry",
                [shape, _named(label, "Geometry"), "Mesh"],
                [
                    Node("GeometryVersion", [124]),
                    Node("Vertices", [points.reshape(-1)]),
                    Node("PolygonVertexIndex", [corners.reshape(-1)]),
                    Node(
                        "LayerElementNormal",
                        [0],
                        [
                            Node("Version", [101]),
                            Node("Name", [""]),
                            Node("MappingInformationType", ["ByPolygonVertex"]),
                            Node("ReferenceInformationType", ["Direct"]),
                            Node("Normals", [np.repeat(normals, 3, axis=0).reshape(-1)]),
                        ],
                    ),
                    Node(
                        "LayerElementMaterial",
                        [0],
                        [
                            Node("Version", [101]),
                            Node("Name", [""]),
                            Node("MappingInformationType", ["AllSame"]),
                            Node("ReferenceInformationType", ["IndexToDirect"]),
                            Node("Materials", [np.zeros(1, dtype=np.int64)]),
                        ],
                    ),
                    Node(
                        "Layer",
                        [0],
                        [Node("Version", [100])]
                        + [
                            Node(
                                "LayerElement",
                                [],
                                [Node("Type", [kind]), Node("TypedIndex", [0])],
                            )
                            for kind in ("LayerElementNormal", "LayerElementMaterial")
                        ],
                    ),
                ],
            )
        )
        objects.append(
            Node(
                "Model",
                [model, _named(label, "Model"), "Mesh"],
                [
                    Node("Version", [232]),
                    Node(
                        "Properties70",
                        [],
                        [
                            _property("Lcl Translation", "Lcl Translation", "", 0.0, 0.0, 0.0),  # no-tr
                            _property("Lcl Rotation", "Lcl Rotation", "", 0.0, 0.0, 0.0),  # no-tr
                            _property("Lcl Scaling", "Lcl Scaling", "", 1.0, 1.0, 1.0),  # no-tr
                            _property("DefaultAttributeIndex", "int", "Integer", 0),
                        ],
                    ),
                    Node("Shading", [True]),
                    Node("Culling", ["CullingOff"]),
                ],
            )
        )
        links += [(model, _Long(0)), (shape, model), (looks[look], model)]
    for index, (look, number) in enumerate(looks.items()):
        objects.append(
            Node(
                "Material",
                [number, _named("Look %d" % (index + 1), "Material"), ""],  # no-tr
                [
                    Node("Version", [102]),
                    Node("ShadingModel", ["phong"]),
                    Node("MultiLayer", [0]),
                    Node(
                        "Properties70",
                        [],
                        [
                            _property("DiffuseColor", "Color", "", *look[:3]),
                            _property("DiffuseFactor", "Number", "", 1.0),
                            _property("Opacity", "double", "Number", look[3]),
                            _property("TransparencyFactor", "Number", "", 1.0 - look[3]),
                        ],
                    ),
                ],
            )
        )
    cm = metres * 100.0
    whole = lambda key, value: _property(key, "int", "Integer", value)  # noqa: E731
    counts = [("GlobalSettings", 1), ("Geometry", len(parts)), ("Model", len(parts))]
    counts.append(("Material", len(looks)))
    top = [
        Node(
            "FBXHeaderExtension",
            [],
            [
                Node("FBXHeaderVersion", [1003]),
                Node("FBXVersion", [VERSION]),
                Node("EncryptionType", [0]),
                Node("Creator", ["Fission 180"]),
            ],
        ),
        Node("FileId", [FILE_ID]),
        Node("CreationTime", [FILE_TIME]),
        Node("Creator", ["Fission 180"]),
        Node(
            "GlobalSettings",
            [],
            [
                Node("Version", [1000]),
                Node(
                    "Properties70",
                    [],
                    [
                        whole("UpAxis", 2),
                        whole("UpAxisSign", 1),
                        whole("FrontAxis", 1),
                        whole("FrontAxisSign", -1),
                        whole("CoordAxis", 0),
                        whole("CoordAxisSign", 1),
                        whole("OriginalUpAxis", 2),
                        whole("OriginalUpAxisSign", 1),
                        _property("UnitScaleFactor", "double", "Number", cm),
                        _property("OriginalUnitScaleFactor", "double", "Number", cm),
                    ],
                ),
            ],
        ),
        Node(
            "Documents",
            [],
            [
                Node("Count", [1]),
                Node("Document", [_Long(1000000), name, "Scene"], [Node("RootNode", [_Long(0)])]),
            ],
        ),
        Node("References"),
        Node(
            "Definitions",
            [],
            [Node("Version", [100]), Node("Count", [sum(n for _k, n in counts)])]
            + [Node("ObjectType", [kind], [Node("Count", [n])]) for kind, n in counts],
        ),
        Node("Objects", [], objects),
        Node("Connections", [], [Node("C", ["OO", child, parent]) for child, parent in links]),
        Node("Takes", [], [Node("Current", [""])]),
    ]
    out = bytearray(MAGIC + struct.pack("<I", VERSION))
    for node in top:
        out += _node_bytes(node, len(out))
    out += b"\0" * 13 + FOOT_ID + b"\0" * 4
    out += b"\0" * (16 - len(out) % 16)
    out += struct.pack("<I", VERSION) + b"\0" * 120 + FOOT_END
    return bytes(out)


def write_fbx(path, parts, name="Design", unit="Millimeter"):
    """Write the parts as a binary FBX (whole or not at all). Returns the number of triangles."""
    from . import export

    data = file_bytes(parts, name, unit)
    with export.whole(path, FileError) as partial:
        with open(partial, "wb") as handle:
            handle.write(data)
    return sum(len(p["triangles"]) for p in parts if len(p.get("points", ())))


# ------------------------------------------------------------------------------------ reading
_ARRAYS = {b"f": "<f4", b"d": "<f8", b"l": "<i8", b"i": "<i4", b"b": "|b1", b"c": "|i1"}
_SCALARS = {b"Y": "<h", b"C": "<?", b"B": "<?", b"I": "<i", b"F": "<f", b"D": "<d", b"L": "<q"}


def _read_values(data, pos, count, end):
    values = []
    for _ in range(count):
        code = data[pos : pos + 1]
        pos += 1
        if code in _SCALARS:
            kind = _SCALARS[code]
            values.append(struct.unpack_from(kind, data, pos)[0])
            pos += struct.calcsize(kind)
        elif code in (b"S", b"R"):
            size = struct.unpack_from("<I", data, pos)[0]
            raw = data[pos + 4 : pos + 4 + size]
            values.append(raw.decode("utf-8", "replace") if code == b"S" else raw)
            pos += 4 + size
        elif code in _ARRAYS:
            length, packed, size = struct.unpack_from("<III", data, pos)
            kind = np.dtype(_ARRAYS[code])
            if not packed:
                size = length * kind.itemsize
            raw = data[pos + 12 : pos + 12 + size]
            if packed:
                want = length * kind.itemsize
                raw = zlib.decompressobj().decompress(raw, want + 1)
            values.append(np.frombuffer(raw, dtype=kind, count=length))
            pos += 12 + size
        else:
            raise FileError(tr("a value of a kind that is not known ({code})", code="%r" % code))
        if pos > end:
            raise FileError(tr("the file stops early"))
    return values


def _binary_nodes(data, version):
    wide = version >= 7500
    head, size = ("<QQQB", 25) if wide else ("<IIIB", 13)

    def read(pos, limit, depth):
        if depth > DEEPEST:
            raise FileError(tr("its nodes are nested without an end"))
        nodes = []
        while pos + size <= limit:
            end, count, length, name_size = struct.unpack_from(head, data, pos)
            if end == 0:
                return nodes
            start = pos + size + name_size
            if not start + length <= end <= limit:
                raise FileError(tr("the file stops early"))
            name = data[pos + size : start].decode("ascii", "replace")
            values = _read_values(data, start, count, end)
            inside = read(start + length, end, depth + 1) if start + length < end else []
            nodes.append(Node(name, values, inside))
            pos = end
        return nodes

    return read(len(MAGIC) + 4, len(data), 0)


_WORD = re.compile(
    r"""\s*(?:;[^\n]*\n\s*)*(?:
        (?P<name>[A-Za-z_][\w|]*)\s*:(?!:)|(?P<text>"[^"]*")|(?P<array>\*\d+)\s*\{\s*a\s*:(?P<list>[^}]*)\}
        |(?P<number>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)|(?P<mark>[{},])|(?P<word>[^\s,{}:"]+)
    )""",
    re.X,
)


def _text_nodes(text):
    """The nodes of a text FBX ("; FBX 7.4.0 project file")."""
    top = Node("")
    stack, current = [top], None
    pos = 0
    while True:
        match = _WORD.match(text, pos)
        if match is None:
            break
        pos = match.end()
        kind = match.lastgroup
        if match.group("name"):
            current = Node(match.group("name"))
            stack[-1].nodes.append(current)
        elif match.group("array"):
            numbers = np.array(match.group("list").replace(",", " ").split(), dtype=float)
            if current is not None:
                current.values.append(numbers)
        elif kind == "mark":
            if match.group("mark") == "{":
                if current is None or len(stack) > DEEPEST:
                    raise FileError(tr("its brackets do not match"))
                stack.append(current)
                current = None
            elif match.group("mark") == "}":
                if len(stack) < 2:
                    raise FileError(tr("its brackets do not match"))
                stack.pop()
                current = None
        elif current is not None:
            if kind == "text":
                current.values.append(match.group("text")[1:-1].replace("&quot;", '"'))
            elif kind == "number":
                word = match.group("number")
                whole = re.fullmatch(r"[-+]?\d+", word)
                current.values.append(int(word) if whole else float(word))
            else:
                current.values.append(match.group("word"))
    if len(stack) != 1:
        raise FileError(tr("the file stops early"))
    return top.nodes


def read_nodes(data):
    """(version, the top nodes) of an FBX file's bytes, binary or text."""
    if data.startswith(MAGIC[:18]):
        if len(data) < len(MAGIC) + 4:
            raise FileError(tr("the file stops early"))
        version = struct.unpack_from("<I", data, len(MAGIC))[0]
        try:
            return version, _binary_nodes(data, version)
        except (struct.error, zlib.error, ValueError) as exc:
            if isinstance(exc, FileError):
                raise
            raise FileError(tr("the file is damaged ({error})", error=str(exc)))
    text = data.decode("utf-8", "replace").lstrip("\ufeff")
    nodes = _text_nodes(text + "\n") if "FBXHeaderExtension" in text else []
    header = next((n for n in nodes if n.name == "FBXHeaderExtension"), None)
    if header is None:
        raise FileError(tr("this is not an FBX file"))
    return int(header.value("FBXVersion", 0) or 0), nodes


def _properties(node):
    """{name: [values]} of a node's Properties70."""
    found = {}
    block = node.first("Properties70") if node is not None else None
    for p in block.every("P") if block is not None else []:
        if p.values:
            found[p.values[0]] = p.values[4:]
    return found


def _turn(angles, order=0):
    """The rotation of three angles in degrees; `order` is FBX's (0: X first, then Y, then Z)."""
    single = []
    for axis, angle in enumerate(angles):
        a = math.radians(float(angle))
        m = np.eye(4)
        i, j = [(1, 2), (2, 0), (0, 1)][axis]
        m[i, i] = m[j, j] = math.cos(a)
        m[j, i], m[i, j] = math.sin(a), -math.sin(a)
        single.append(m)
    names = ["XYZ", "XZY", "YZX", "YXZ", "ZXY", "ZYX"]
    out = np.eye(4)
    for letter in names[order] if 0 <= order < 6 else "XYZ":
        out = single["XYZ".index(letter)] @ out
    return out


def _shift(v):
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _place(props, key, default):
    values = props.get(key) or default
    return [float(v) for v in values[:3]] if len(values) >= 3 else list(default)


def _local_matrix(props):
    """A model's place in its parent (the FBX help's formula: T Roff Rp Rpre R Rpost-1 Rp-1
    Soff Sp S Sp-1)."""
    none, one = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
    order = int((props.get("RotationOrder") or [0])[0])
    if not int((props.get("RotationActive") or [1])[0]):
        before = after = np.eye(4)
        order = 0
    else:
        before = _turn(_place(props, "PreRotation", none))
        after = np.linalg.inv(_turn(_place(props, "PostRotation", none)))
    pivot = _place(props, "RotationPivot", none)
    spivot = _place(props, "ScalingPivot", none)
    size = np.diag(_place(props, "Lcl Scaling", one) + [1.0])  # no-tr
    steps = [
        _shift(_place(props, "Lcl Translation", none)),  # no-tr
        _shift(_place(props, "RotationOffset", none)),
        _shift(pivot),
        before,
        _turn(_place(props, "Lcl Rotation", none), order),  # no-tr
        after,
        _shift([-v for v in pivot]),
        _shift(_place(props, "ScalingOffset", none)),
        _shift(spivot),
        size,
        _shift([-v for v in spivot]),
    ]
    out = np.eye(4)
    for step in steps:
        out = out @ step
    return out


def _own_matrix(props):
    """What a model does to its geometry only (Geometric...), not to the models in it."""
    none = (0.0, 0.0, 0.0)
    return (
        _shift(_place(props, "GeometricTranslation", none))
        @ _turn(_place(props, "GeometricRotation", none))
        @ np.diag(_place(props, "GeometricScaling", (1.0, 1.0, 1.0)) + [1.0])
    )


def _to_z_up(settings):
    """The turn that puts the file's axes on X right, Y back, Z up (the design's)."""

    def number(key, default):
        return int((settings.get(key) or [default])[0])

    axes = [
        (number("CoordAxis", 0), number("CoordAxisSign", 1), (1, 0, 0)),
        (number("FrontAxis", 2), number("FrontAxisSign", 1), (0, -1, 0)),
        (number("UpAxis", 1), number("UpAxisSign", 1), (0, 0, 1)),
    ]
    m = np.eye(4)
    if sorted(a for a, _s, _t in axes) != [0, 1, 2]:
        return m
    m[:3, :3] = 0.0
    for axis, sign, target in axes:
        m[:3, axis] = np.array(target, dtype=float) * (1 if sign >= 0 else -1)
    return m


def read_fbx(path):
    """(points, facets, facts) of an FBX: every mesh where it stands, Z up, in the Unit Type
    facts["unit"]. facts: objects, colours, unit, version."""
    with open(path, "rb") as handle:
        version, top = read_nodes(handle.read())
    if version < 7000:
        raise FileError(
            tr("it is an old FBX (version {version}): save it as FBX 7 (2011 or newer) in the other "
            "program", version="%.1f" % (version / 1000.0))
        )
    part = {n.name: n for n in top}
    settings = _properties(part.get("GlobalSettings"))
    unit, factor = files.unit_named(float((settings.get("UnitScaleFactor") or [1.0])[0]) / 100.0)
    models, shapes, colours = {}, {}, False
    for node in part["Objects"].nodes if "Objects" in part else []:
        if not node.values:
            continue
        if node.name == "Model":
            models[node.values[0]] = _properties(node)
        elif node.name == "Geometry" and node.first("PolygonVertexIndex") is not None:
            shapes[node.values[0]] = node
        elif node.name in ("Material", "Texture"):
            colours = True
    parents, wearers = {}, {}
    for link in part["Connections"].nodes if "Connections" in part else []:
        if len(link.values) < 3 or link.values[0] != "OO":
            continue
        child, parent = link.values[1:3]
        if child in models:
            if parent in models:
                parents[child] = parent
        elif child in shapes and parent in models:
            wearers.setdefault(child, []).append(parent)
    base = _to_z_up(settings)
    world = {}

    def stands(model):
        chain = []
        while model is not None and model not in world:
            if model in chain:
                raise FileError(tr("its models are in each other without an end"))
            chain.append(model)
            model = parents.get(model)
        for name in reversed(chain):
            above = parents.get(name)
            world[name] = (world[above] if above is not None else base) @ _local_matrix(
                models[name]
            )
        return world

    out_points, out_facets, size, count = [], [], 0, 0
    for number, node in shapes.items():
        points = np.asarray(node.value("Vertices", ()), dtype=float)
        ends = np.asarray(node.value("PolygonVertexIndex", ()), dtype=np.int64)
        if len(points) % 3:
            raise FileError(tr("its points are not complete"))
        if not len(points) or not len(ends):
            continue
        last = np.nonzero(ends < 0)[0]
        counts = np.diff(np.concatenate([[-1], last]))
        corners = np.where(ends < 0, -ends - 1, ends)[: int(counts.sum())]
        points = points.reshape(-1, 3)
        facets = files.cut_polygons(points, counts, corners)
        for wearer in wearers.get(number, []) or [None]:
            matrix = base
            if wearer is not None:
                matrix = stands(wearer)[wearer] @ _own_matrix(models[wearer])
            p, f = files.moved(points, facets, matrix)
            out_points.append(p * factor)
            out_facets.append(f + size)
            size += len(p)
            count += len(f)
            if count > files.MAX_FACETS:
                raise FileError(tr("it holds more than {most} triangles", most=files.MAX_FACETS))
    facts = {"objects": len(out_facets), "colours": colours, "unit": unit, "version": version}
    if not out_facets:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), facts
    return np.concatenate(out_points), np.concatenate(out_facets), facts
