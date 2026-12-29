# SPDX-License-Identifier: LGPL-2.1-or-later
"""The names of the bodies in a STEP file (G-10), pure Python.

A STEP file names its products (Fission 180's components) and, on their own, the solids of a
product: ``#45=MANIFOLD_SOLID_BREP('Lid',#46);``. FreeCAD writes that name empty and does not read
it, so the bodies of a component came back as Body1, Body2. ``write_names`` fills the names into a
file FreeCAD wrote; ``read_names`` finds them in any file (Fusion, SolidWorks and others
write them too).

FreeCAD keeps a product's solids in the file's order but not the file's entity numbers, so a
part is recognised by its product's name and the number of faces of each solid; parts alike in
both take the file's names in turn.
"""

import re

_SOLID = rb"(?:MANIFOLD_SOLID_BREP|FACETED_BREP|BREP_WITH_VOIDS)"
_STRING = rb"'((?:[^']|'')*)'"
_SOLIDS = re.compile(rb"#(\d+)\s*=\s*" + _SOLID + rb"\s*\(\s*" + _STRING + rb"([^;]*);")
_EMPTY = ("", "NONE", "UNNAMED")


# -- STEP strings ------------------------------------------------------------------------------
def encode(text):
    """`text` as the inside of a STEP string (ISO 10303-21: only ASCII, the rest as \\X2\\)."""
    out = []
    wide = []

    def flush():
        if wide:
            out.append("\\X2\\%s\\X0\\" % "".join(wide))
            del wide[:]

    for char in text:
        if " " <= char <= "~":
            flush()
            out.append({"'": "''", "\\": "\\\\"}.get(char, char))
        elif char >= " ":
            units = char.encode("utf-16-be")
            wide.extend("%02X%02X" % (units[i], units[i + 1]) for i in range(0, len(units), 2))
    flush()
    return "".join(out)


def decode(raw):
    """The text of the inside of a STEP string (bytes)."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    text = re.sub(r"[\r\n]", "", text).replace("''", "'")

    def wide(match):
        size = 4 if match.group(1) == "2" else 8
        digits = match.group(2)
        try:
            data = bytes.fromhex(digits[: len(digits) - len(digits) % size])
            return data.decode("utf-16-be" if size == 4 else "utf-32-be", "replace")
        except ValueError:
            return ""

    def one(match):
        if match.group(0) == "\\\\":
            return "\\"
        if match.group(1):
            return wide(match)
        if match.group(3):
            return bytes.fromhex(match.group(3)).decode("latin-1")
        return chr(ord(match.group(4)) + 128)

    return re.sub(
        r"\\\\|\\X([24])\\([0-9A-Fa-f]*)\\X0\\|\\X\\([0-9A-Fa-f]{2})|\\S\\(.)", one, text
    ).strip()


# -- the file's products and their solids --------------------------------------------------------
def _refs(raw):
    return [int(n) for n in re.findall(rb"#(\d+)", raw)]


_KINDS = (  # (what products() reads; a name that is the beginning of another one is told apart by the bracket after it)
    rb"CLOSED_SHELL", rb"OPEN_SHELL", rb"ORIENTED_CLOSED_SHELL", rb"PRODUCT", rb"PRODUCT_DEFINITION_FORMATION",
    rb"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE", rb"PRODUCT_DEFINITION",
    rb"PRODUCT_DEFINITION_WITH_ASSOCIATED_DOCUMENTS", rb"PRODUCT_DEFINITION_SHAPE", rb"(?:[A-Z_]*_)?SHAPE_REPRESENTATION",
    rb"SHAPE_REPRESENTATION_RELATIONSHIP", rb"SHAPE_DEFINITION_REPRESENTATION",
)  # fmt: skip


def _entities(data, *kinds):
    """{kind: {number: what is between the brackets}} of the entities of these kinds, in one go through the file
    (which is mostly points and lines)."""
    found = {}
    pattern = rb"#(\d+)\s*=\s*(" + b"|".join(kinds) + rb")\s*\(((?:'(?:[^']|'')*'|[^';])*)\)\s*;"
    for match in re.finditer(pattern, data):
        found.setdefault(match.group(2), {})[int(match.group(1))] = match.group(3)
    return found


def products(data):
    """[(product name, [(solid's number, its name, its face count)])] of a STEP file's bytes, in
    the file's order, for every product with solids of its own."""
    solids = {int(m.group(1)): (decode(m.group(2)), m.group(3)) for m in _SOLIDS.finditer(data)}
    if not solids:
        return []
    tables = _entities(data, *_KINDS)

    def of(*kinds):
        return {number: body for kind in kinds for number, body in tables.get(kind, {}).items()}

    shells = {number: len(_refs(body)) for number, body in of(b"CLOSED_SHELL", b"OPEN_SHELL").items()}
    for number, body in of(b"ORIENTED_CLOSED_SHELL").items():
        refs = _refs(body)
        if refs:
            shells[number] = shells.get(refs[0], 0)
    names = {}
    for number, body in of(b"PRODUCT").items():
        parts = re.findall(_STRING, body)
        # (its id, its name: some programs fill in only one of them)
        names[number] = decode(parts[1] if len(parts) > 1 and parts[1].strip() else parts[0])
    formations = of(b"PRODUCT_DEFINITION_FORMATION", b"PRODUCT_DEFINITION_FORMATION_WITH_SPECIFIED_SOURCE")
    definitions = of(b"PRODUCT_DEFINITION", b"PRODUCT_DEFINITION_WITH_ASSOCIATED_DOCUMENTS")
    shapes = of(b"PRODUCT_DEFINITION_SHAPE")
    representations = {
        n: _refs(re.sub(_STRING, b"", body))
        for n, body in of(*(kind for kind in tables if kind.endswith(b"SHAPE_REPRESENTATION"))).items()
    }
    same = {}  # a representation -> the ones that show the same shape another way
    for body in of(b"SHAPE_REPRESENTATION_RELATIONSHIP").values():
        pair = _refs(re.sub(_STRING, b"", body))[-2:]
        if len(pair) == 2:
            same.setdefault(pair[0], []).append(pair[1])
            same.setdefault(pair[1], []).append(pair[0])

    def first(table, number):
        refs = _refs(re.sub(_STRING, b"", table.get(number, b"")))
        return refs[0] if refs else None

    found = []
    links = of(b"SHAPE_DEFINITION_REPRESENTATION")
    for number in sorted(links):
        refs = _refs(links[number])
        if len(refs) < 2:
            continue
        product = first(formations, first(definitions, first(shapes, refs[0])))
        if product not in names:
            continue
        inside, seen, todo = [], set(), [refs[1]]
        while todo:
            shown = todo.pop(0)
            if shown in seen:
                continue
            seen.add(shown)
            inside += [i for i in representations.get(shown, []) if i in solids]
            todo += same.get(shown, [])
        if inside:
            listed = [
                (i, solids[i][0], sum(shells.get(s, 0) for s in _refs(solids[i][1])))
                for i in inside
            ]
            found.append((names[product], listed))
    return found


def product_names(data):
    """The names of all products of a STEP file's bytes."""
    out = []
    for body in _entities(data, rb"PRODUCT").get(b"PRODUCT", {}).values():
        parts = re.findall(_STRING, body)
        out += [decode(raw) for raw in parts[:2] if raw.strip()]
    return out


class _Turns:
    """Parts by name and faces, given out in turn to parts alike in both."""

    def __init__(self, entries):
        """entries: [(name, face counts, value)]."""
        self.exact, self.count = {}, {}
        for name, faces, value in entries:
            self.exact.setdefault((name, tuple(faces)), []).append(value)
            self.count.setdefault((name, len(faces)), []).append(value)

    def take(self, name, faces):
        found = self.exact.get((name, tuple(faces)))
        if found:
            value = found.pop(0) if len(found) > 1 else found[0]
            return value
        # a solid read with its faces split another way: only a part of its own name will do
        alike = self.count.get((name, len(faces)), [])
        return alike[0] if len(alike) == 1 else None


# -- writing -------------------------------------------------------------------------------------
def write_names(path, parts):
    """Put the bodies' names into the STEP file at `path`. parts: [(product name, [(body name,
    its solid's face count)])] in the order written. Returns how many solids got a name."""
    if not any(name for _product, listed in parts for name, _faces in listed):
        return 0
    with open(path, "rb") as handle:
        data = handle.read()
    turns = _Turns(
        [(product.strip(), [f for _n, f in listed], listed) for product, listed in parts]
    )
    wanted = {}
    for product, listed in products(data):
        mine = turns.take(product, [faces for _i, _name, faces in listed])
        if mine is None:
            continue
        for (number, _name, _faces), (name, _count) in zip(listed, mine):
            wanted[number] = name
    if not wanted:
        return 0

    def named(match):
        name = wanted.get(int(match.group(1)))
        if not name:
            return match.group(0)
        start, end = match.start(2) - match.start(0), match.end(2) - match.start(0)
        whole = match.group(0)
        return whole[:start] + encode(name).encode("ascii") + whole[end:]

    data = _SOLIDS.sub(named, data)
    with open(path, "wb") as handle:
        handle.write(data)
    return len(wanted)


# -- reading -------------------------------------------------------------------------------------
class Names:
    """The body names of a STEP file: ``of(part name, face counts)`` gives the names of its
    solids ("" for one without), in order. Nothing is ever raised for a file that says less."""

    def __init__(self, data=b""):
        self._turns = None
        if any(decode(m.group(2)).upper() not in _EMPTY for m in _SOLIDS.finditer(data)):
            self._turns = _Turns(
                [(name, [f for _i, _n, f in listed], listed) for name, listed in products(data)]
            )

    def of(self, name, faces):
        listed = None
        if self._turns is not None:
            listed = self._turns.take(name.strip(), faces)
            if listed is None:  # (FreeCAD numbers a part's name in use: "Case001")
                listed = self._turns.take(re.sub(r"\d{3}$", "", name).strip(), faces)
        if listed is None:
            return [""] * len(faces)
        return ["" if n.upper() in _EMPTY else n for _i, n, _f in listed]


def read_names(path):
    """The body names in the STEP file at `path` (a Names; empty when it cannot be read)."""
    with open(path, "rb") as handle:
        return Names(handle.read())
