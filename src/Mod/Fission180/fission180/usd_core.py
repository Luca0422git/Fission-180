# SPDX-License-Identifier: LGPL-2.1-or-later
"""USD files read (.usda text, .usdc binary, .usd either, .usdz a package of them): the meshes
where they stand. No FreeCAD, no Qt, no USD library. export_usd.py writes them. Unit tested
(test_usd_core.py), also against files Pixar's own library and Blender wrote.

Followed: transforms (all xformOps), references and payloads to other prims, to files in the
package or beside the file, variants chosen in the file, what is switched off or hidden, the
unit and the up axis. An animated value is taken at its first time. Shapes USD names without
points (Cube, Sphere, curves...) are left out and counted."""

import math
import os
import re
import zipfile

import numpy as np

from . import mesh_files_core as files
from . import usd_crate_core as crate
from .mesh_files_core import FileError
from .i18n import tr

ENDINGS = (".usd", ".usda", ".usdc", ".usdz")
DEEPEST = 64
SHAPES = ("Cube", "Sphere", "Cylinder", "Cone", "Capsule", "Plane", "PointInstancer")
SHAPES += ("BasisCurves", "NurbsCurves", "NurbsPatch", "Points", "HermiteCurves", "TetMesh")


class Prim:
    __slots__ = ("name", "kind", "type", "fields", "values", "children", "variants", "home")

    def __init__(self, name, kind="def", type_=""):
        self.name, self.kind, self.type = name, kind, type_
        self.fields, self.values, self.children, self.variants = {}, {}, {}, {}
        self.home = None  # the layer it was read from


class Layer:
    def __init__(self, name):
        self.name = name
        self.fields = {}
        self.root = Prim("")

    def prim(self, path):
        found = self.root
        for word in [w for w in path.split("/") if w]:
            found = found.children.get(word)
            if found is None:
                return None
        return found


# ------------------------------------------------------------------------------- text (.usda)
_TOKEN = re.compile(
    r"""(?:\s+|\#[^\n]*)*(?:
      (?P<text>\"\"\"(?:[^\\]|\\.)*?\"\"\"|'''(?:[^\\]|\\.)*?'''|"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')
     |(?P<asset>@@@.*?@@@|@[^@\n]*@)
     |(?P<path><[^>\n]*>)
     |(?P<number>[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?(?!\w))
     |(?P<word>[^\W\d][\w:.|-]*)
     |(?P<mark>[()\[\]{}=,;:&-])
    )""",
    re.X | re.S,
)
_LIST = re.compile(r"\[([-+0-9.eE,()\s]*)\]")
_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "'": "'", "\\": "\\"}
_HOW = ("prepend", "append", "add", "delete", "reorder")


class _Text:
    """The words of a text layer, one after the other."""

    def __init__(self, text):
        self.text, self.pos = text, 0
        self.kind = self.word = None
        self.step()

    def step(self):
        match = _TOKEN.match(self.text, self.pos)
        if match is None:
            left = self.text[self.pos :]
            if re.sub(r"\#[^\n]*", "", left).strip():
                raise FileError(tr("line {line} cannot be read", line=self.text[: self.pos].count("\n") + 1))
            self.kind = self.word = None
            return
        self.start, self.pos = match.start(match.lastgroup), match.end()
        self.kind, self.word = match.lastgroup, match.group(match.lastgroup)

    def take(self, mark=None):
        word = self.word
        if self.kind is None or mark is not None and word != mark:
            line = self.text[: self.pos].count("\n") + 1
            if self.kind is None:
                raise FileError(tr("the file stops early"))
            raise FileError(tr("line {line}: {word} where {mark} was expected", line=line, word=word, mark=mark))
        self.step()
        return word

    def string(self):
        quotes = 3 if self.word[:3] in ('"""', "'''") else 1
        text = self.take()[quotes:-quotes]
        return re.sub(r"\\(.)", lambda m: _ESCAPES.get(m.group(1), m.group(1)), text, flags=re.S)

    def value(self, depth=0):
        if depth > DEEPEST:
            raise FileError(tr("its values are nested without an end"))
        if self.word == "[":
            quick = _LIST.match(self.text, self.start)
            if quick:  # (points and corner numbers: millions of them)
                inside = quick.group(1)
                self.pos = quick.end()
                self.step()
                flat = inside.replace("(", " ").replace(")", " ").replace(",", " ").split()
                numbers = np.array(flat, dtype=float)
                rows = inside.count("(")
                if rows and "((" not in re.sub(r"\s", "", inside) and len(numbers) % rows == 0:
                    return numbers.reshape(rows, -1)
                return numbers
        if self.word in ("(", "["):
            end = ")" if self.take() == "(" else "]"
            found = []
            while self.word != end:
                found.append(self.value(depth + 1))
                if self.word == ",":
                    self.take()
            self.take(end)
            return found
        if self.word == "{":
            return self.dictionary(depth)
        if self.kind == "text":
            return self.string()
        if self.kind == "asset":
            word = self.take()
            asset = word.strip("@")
            path = self.take()[1:-1] if self.kind == "path" else ""
            if self.word == "(":
                self.skip()
            return ("@", asset, path)
        if self.kind == "path":
            path = self.take()[1:-1]
            if self.word == "(":
                self.skip()
            return ("@", "", path)
        if self.kind == "number":
            return float(self.take())
        if self.word == "-":
            self.take()
            word = self.take()
            if word == "inf":
                return -math.inf
            raise FileError(tr("a value cannot be read (-{word})", word=word))
        if self.kind == "word":
            word = self.take()
            return {"true": True, "false": False, "None": None, "inf": math.inf}.get(word, word)
        raise FileError(
            tr("line {line} cannot be read ({word})", line=self.text[: self.pos].count("\n") + 1, word=self.word)
        )

    def skip(self):
        """Over a bracket and all that is in it."""
        depth = 0
        while True:
            if self.kind == "mark" and self.word in "([{":
                depth += 1
            elif self.kind == "mark" and self.word in ")]}":
                depth -= 1
            self.take()
            if depth == 0:
                return

    def dictionary(self, depth):
        """{ type name = value ... } or the samples { time: value, ... }: the samples come out
        as ("samples", the first value)."""
        self.take("{")
        found, first = {}, None
        while self.word != "}":
            if self.kind == "number" or self.word == "-":
                self.value()
                self.take(":")
                value = self.value(depth + 1)
                first = first or ("samples", value)
            else:
                words = []
                while self.word != "=":
                    words.append(self.string() if self.kind == "text" else self.take())
                self.take("=")
                found[words[-1] if words else ""] = self.value(depth + 1)
            if self.word in (",", ";"):
                self.take()
        self.take("}")
        return first or found


def _listed(value):
    """The references of a value: [(file, prim)]."""
    if isinstance(value, tuple) and value and value[0] == "@":
        return [value[1:]]
    if isinstance(value, list):
        return [v[1:] for v in value if isinstance(v, tuple) and v and v[0] == "@"]
    return []


def _metadata(words):
    """The ( ... ) after a prim's or layer's head."""
    fields = {}
    if words.word != "(":
        return fields
    words.take("(")
    while words.word != ")":
        if words.kind == "text":  # (a comment)
            words.string()
            continue
        if words.word in (";", ","):
            words.take()
            continue
        how = words.take() if words.word in _HOW else ""
        name = words.take()
        words.take("=")
        value = words.value()
        if name in ("references", "payload"):
            if how not in ("delete", "reorder"):
                fields.setdefault(name, []).extend(_listed(value))
        elif name == "variants":
            fields["variantSelection"] = value if isinstance(value, dict) else {}
        elif not how:
            fields[name] = value
    words.take(")")
    return fields


def _prim_body(words, prim, depth):
    if depth > DEEPEST:
        raise FileError(tr("its prims are nested without an end"))
    words.take("{")
    while words.word != "}":
        if words.word == ";":
            words.take()
        elif words.word in ("def", "over", "class"):
            _prim(words, prim, depth + 1)
        elif words.word == "variantSet":
            words.take()
            choices = prim.variants.setdefault(words.string(), {})
            words.take("=")
            words.take("{")
            while words.word != "}":
                name = words.string()
                choice = choices[name] = Prim(name)
                choice.fields = _metadata(words)
                _prim_body(words, choice, depth + 1)
            words.take("}")
        else:
            _property(words, prim)
    words.take("}")


def _property(words, prim):
    line = []
    while words.word not in ("=", "}", None) and words.kind in ("word", "mark"):
        if words.word == "(":
            words.skip()
            return
        line.append(words.take())
        if words.word not in ("=", "[", "]", "(") and words.kind == "word" and len(line) > 1:
            # (the next declaration already, when this one had no value)
            if words.text.rfind("\n", 0, words.start) >= words.text.rfind(line[-1], 0, words.start):
                return
    if words.word != "=":
        if not line:
            raise FileError(
                tr("line {line} cannot be read", line=words.text[: words.pos].count("\n") + 1)
            )
        return
    words.take("=")
    value = words.value()
    if words.word == "(":
        words.skip()
    name = line[-1]
    if name.endswith(".timeSamples"):
        if isinstance(value, tuple) and value[0] == "samples":
            prim.values.setdefault(name[: -len(".timeSamples")], value[1])
    elif not name.endswith(".connect") and value is not None:
        prim.values[name] = value


def _prim(words, parent, depth):
    kind = words.take()
    type_ = words.take() if words.kind == "word" else ""
    name = words.string()
    prim = parent.children.get(name)
    if prim is None:
        prim = parent.children[name] = Prim(name, kind, type_)
    prim.fields.update(_metadata(words))
    _prim_body(words, prim, depth)


def read_text(text, name=""):
    words = _Text(text)
    layer = Layer(name)
    layer.fields = _metadata(words)
    while words.kind is not None:
        if words.word in ("def", "over", "class"):
            _prim(words, layer.root, 0)
        else:
            words.take()
    return layer


# ----------------------------------------------------------------------------- binary (.usdc)
_VARIANT = re.compile(r"\{([^=}]*)=([^}]*)\}")


def read_binary(data, name=""):
    layer = Layer(name)
    found = crate.read_layer(data)
    layer.fields = found.get("/", (0, {}))[1]

    def at(path):
        """The prim (or variant) of a path, made when it is not there yet."""
        here = layer.root
        for word in [w for w in path.split("/") if w]:
            pieces = [("", word)] if "{" not in word else []
            if "{" in word:
                pieces = [("", _VARIANT.sub("|", word).split("|")[0])]
                pieces += _VARIANT.findall(word)
                rest = word.rsplit("}", 1)[1]
                if rest:
                    pieces.append(("", rest))
            for kind, piece in pieces:
                if kind:
                    choices = here.variants.setdefault(kind, {})
                    if piece:
                        here = choices.setdefault(piece, Prim(piece))
                elif piece:
                    if piece not in here.children:
                        here.children[piece] = Prim(piece, "over")
                    here = here.children[piece]
        return here

    order = {}
    for path, (kind, fields) in found.items():
        if path is None or path == "/":
            continue
        if kind in (crate.ATTRIBUTE, crate.RELATIONSHIP):
            owner, _dot, name_ = path.rpartition(".")
            value = fields.get("default")
            if value is None:
                value = fields.get("timeSamples")
            if value is not None:
                order.setdefault(owner, []).append((name_, value))
        else:
            prim = at(path)
            prim.fields.update(fields)
            if kind == crate.PRIM:
                prim.kind = fields.get("specifier") or "over"
                prim.type = fields.get("typeName") or ""
    for owner, values in order.items():
        at(owner).values.update(values)
    return layer


def read_layer(data, name=""):
    """A layer from a file's bytes, text or binary, whatever its ending says."""
    if data[:8] == crate.MAGIC:
        return read_binary(data, name)
    text = data.decode("utf-8", "replace").lstrip("\ufeff")
    if not text.startswith("#usda"):
        raise FileError(tr("this is not a USD file"))
    return read_text(text, name)


# ---------------------------------------------------------------------------------- the scene
class _Files:
    """Where a file's references are looked for: in its package, or beside it on the disk."""

    def __init__(self, path):
        self.path = os.path.abspath(path)
        self.archive = None
        self.layers = {}
        with open(path, "rb") as handle:
            head = handle.read(4)
        if head == b"PK\x03\x04":
            try:
                self.archive = zipfile.ZipFile(path)
            except zipfile.BadZipFile:
                raise FileError(tr("the package is damaged or cut off"))
            names = [
                n for n in self.archive.namelist() if n.lower().endswith((".usda", ".usdc", ".usd"))
            ]
            if not names:
                raise FileError(tr("the package has no USD file in it"))
            self.first = names[0]
        else:
            self.first = self.path

    def close(self):
        if self.archive is not None:
            self.archive.close()

    def layer(self, name):
        if name not in self.layers:
            if self.archive is not None:
                data = self.archive.read(name)
            else:
                with open(name, "rb") as handle:
                    data = handle.read()
            self.layers[name] = read_layer(data, name)
        return self.layers[name]

    def beside(self, layer, asset):
        """The layer `asset` names, as seen from `layer`; None when it is not there."""
        if not asset:
            return layer
        if self.archive is not None:
            folder = os.path.dirname(layer.name)
            names = set(self.archive.namelist())
            for name in (os.path.normpath(os.path.join(folder, asset)), os.path.normpath(asset)):
                name = name.replace("\\", "/")
                if name in names:
                    return self.layer(name)
            return None
        if "://" in asset or asset.startswith(("\\\\", "//")):
            return None  # (nothing is fetched from another computer)
        name = os.path.normpath(os.path.join(os.path.dirname(layer.name), asset))
        if not name.lower().endswith(ENDINGS) or not os.path.isfile(name):
            return None
        if name.lower().endswith(".usdz"):
            return None
        return self.layer(name)


def _matrix(values):
    """A USD matrix (rows, points on the left) as numpy multiplies (points on the right)."""
    return np.asarray(values, dtype=float).reshape(4, 4).T


def _turned(axis, angle):
    a = math.radians(float(angle))
    m = np.eye(4)
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m[i, i] = m[j, j] = math.cos(a)
    m[j, i], m[i, j] = math.sin(a), -math.sin(a)
    return m


def _operation(kind, value):
    m = np.eye(4)
    if kind == "translate":
        m[:3, 3] = np.asarray(value, dtype=float).reshape(3)
    elif kind == "scale":
        m[:3, :3] = np.diag(np.asarray(value, dtype=float).reshape(3))
    elif kind == "transform":
        m = _matrix(value)
    elif kind == "orient":
        w, x, y, z = np.asarray(value, dtype=float).reshape(4)
        size = math.sqrt(w * w + x * x + y * y + z * z) or 1.0
        w, x, y, z = w / size, x / size, y / size, z / size
        m[:3, :3] = [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    elif kind in ("rotateX", "rotateY", "rotateZ"):
        m = _turned("XYZ".index(kind[-1]), value)
    elif re.fullmatch(r"rotate[XYZ]{3}", kind):
        angles = np.asarray(value, dtype=float).reshape(3)
        for letter in kind[6:]:  # (the first letter turns first)
            m = _turned("XYZ".index(letter), angles["XYZ".index(letter)]) @ m
    elif kind in ("translateX", "translateY", "translateZ"):
        m["XYZ".index(kind[-1]), 3] = float(value)
    elif kind in ("scaleX", "scaleY", "scaleZ"):
        m["XYZ".index(kind[-1]), "XYZ".index(kind[-1])] = float(value)
    return m


def _place(values):
    """(the prim's transform, whether it leaves its parents' out)."""
    out, alone = np.eye(4), False
    order = values.get("xformOpOrder")
    for name in order if isinstance(order, (list, tuple)) else []:
        if name == "!resetXformStack!":
            out, alone = np.eye(4), True
            continue
        back = name.startswith("!invert!")
        name = name[len("!invert!") :] if back else name
        value = values.get(name)
        if value is None:
            continue
        step = _operation(name.split(":")[1] if ":" in name else name, value)
        out = out @ (np.linalg.inv(step) if back else step)
    return out, alone


def _over(strong, weak):
    """One prim from two that say something of it: what `strong` says goes first."""
    prim = Prim(strong.name or weak.name, strong.kind, strong.type or weak.type)
    if strong.kind == "over":
        prim.kind = weak.kind
    prim.home = strong.home or weak.home
    prim.fields = dict(weak.fields, **strong.fields)
    prim.values = dict(weak.values, **strong.values)
    prim.variants = dict(weak.variants, **strong.variants)
    prim.children = dict(strong.children)
    for name, child in weak.children.items():
        mine = prim.children.get(name)
        prim.children[name] = child if mine is None else _over(mine, child)
    return prim


class _Scene:
    def __init__(self, files_):
        self.files = files_
        self.points, self.facets = [], []
        self.size = self.count = self.objects = 0
        self.left_out, self.missing = {}, set()
        self.colours = False

    def _composed(self, prim, layer, depth):
        """The prim with its chosen variants, references and payloads put in; the layer its
        children's own references are looked for from."""
        chosen = prim.fields.get("variantSelection") or {}
        for name, choices in list(prim.variants.items()):
            choice = choices.get(chosen.get(name))
            if choice is not None:
                prim = _over(prim, choice)
                prim.variants = {k: v for k, v in prim.variants.items() if k != name}
        found = list(prim.fields.get("references") or []) + list(prim.fields.get("payload") or [])
        prim_layer = layer
        for asset, path in found:
            other = self.files.beside(layer, asset)
            if other is None:
                self.missing.add(asset)
                continue
            path = path or "/" + str(other.fields.get("defaultPrim") or "")
            target = other.prim(path) if path != "/" else None
            if target is None:
                self.missing.add(asset or path)
                continue
            if depth > DEEPEST:
                raise FileError(tr("its references name each other without an end"))
            target, prim_layer = self._composed(target, other, depth + 1)
            prim = _over(prim, target)
        return prim, prim_layer

    def walk(self, prim, layer, matrix, base, depth=0):
        if depth > DEEPEST:
            raise FileError(tr("its references name each other without an end"))
        if prim.kind == "class" or prim.fields.get("active") is False:
            return
        prim, layer = self._composed(prim, layer, depth)
        if prim.kind != "def":
            return
        if prim.values.get("visibility") == "invisible":
            return
        if prim.values.get("purpose") in ("guide", "proxy"):
            return
        place, alone = _place(prim.values)
        matrix = (base if alone else matrix) @ place
        if prim.type == "Mesh":
            self._mesh(prim, matrix)
        elif prim.type in SHAPES:
            self.left_out[prim.type] = self.left_out.get(prim.type, 0) + 1
            if prim.type == "PointInstancer":
                return  # (what it copies is not itself in the scene)
        elif prim.type == "Material":
            self.colours = True
        for child in prim.children.values():
            self.walk(child, layer, matrix, base, depth + 1)

    def _mesh(self, prim, matrix):
        points = np.asarray(prim.values.get("points", ()), dtype=float).reshape(-1, 3)
        counts = np.asarray(prim.values.get("faceVertexCounts", ()), dtype=np.int64).reshape(-1)
        corners = np.asarray(prim.values.get("faceVertexIndices", ()), dtype=np.int64).reshape(-1)
        if not len(points) or not len(counts):
            return
        holes = prim.values.get("holeIndices")
        if holes is not None and len(holes):
            keep = np.ones(len(counts), dtype=bool)
            keep[np.asarray(holes, dtype=np.int64)] = False
            corners = corners[np.repeat(keep, counts)]
            counts = counts[keep]
        facets = files.cut_polygons(points, counts, corners)
        if prim.values.get("orientation") == "leftHanded":
            facets = facets[:, ::-1]
        points, facets = files.moved(points, facets, matrix)
        self.points.append(points)
        self.facets.append(facets + self.size)
        self.size += len(points)
        self.count += len(facets)
        self.objects += 1
        self.colours = self.colours or "primvars:displayColor" in prim.values
        if self.count > files.MAX_FACETS:
            raise FileError(tr("it holds more than {count} triangles", count=files.MAX_FACETS))


def read_usd(path):
    """(points, facets, facts) of a USD file: every mesh where it stands, Z up, in the Unit Type
    facts["unit"]. facts: objects, colours, unit, left_out ({kind: how many shapes that are no
    meshes}), missing (files it names that are not there)."""
    source = _Files(path)
    try:
        layer = source.layer(source.first)
        metres = layer.fields.get("metersPerUnit")
        unit, factor = files.unit_named(0.01 if metres is None else float(metres))
        base = np.eye(4)
        if str(layer.fields.get("upAxis") or "Y").upper() != "Z":
            base[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]
        scene = _Scene(source)
        for prim in layer.root.children.values():
            scene.walk(prim, layer, base, base)
    except (zipfile.BadZipFile, KeyError, IndexError, ValueError, np.linalg.LinAlgError) as exc:
        if isinstance(exc, FileError):
            raise
        raise FileError(tr("the file is damaged ({error})", error=str(exc)))
    finally:
        source.close()
    facts = {
        "objects": scene.objects,
        "colours": scene.colours,
        "unit": unit,
        "left_out": scene.left_out,
        "missing": sorted(scene.missing),
    }
    if not scene.facets:
        return np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64), facts
    return np.concatenate(scene.points) * factor, np.concatenate(scene.facets), facts
