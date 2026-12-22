# SPDX-License-Identifier: LGPL-2.1-or-later
"""Writing big meshes as STL, 3MF and OBJ (export.py uses this from BIG triangles on). Numpy
only: no FreeCAD, no Qt.

FreeCAD's writers hold the window for the whole time and cannot be stopped: 4 million triangles
took 31 s as 3MF (packed twice, once more for the names), 18 s as OBJ. Here the file is written
in pieces, tick(0..1) is called after each one (it raises to stop), and a 3MF is packed once.

`bodies`: [(name, points (n, 3), facets (m, 3))]; `scale` turns mm into the file's unit."""

import struct
import zipfile
from xml.sax.saxutils import quoteattr

import numpy as np

BIG = 200000  # triangles from which export.py writes here
PIECE = 100000  # lines or triangles written between two ticks

_TYPES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
    ' <Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
    ' <Default Extension="model" '
    'ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n</Types>\n'
)
_RELS = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
    ' <Relationship Target="/3D/3dmodel.model" Id="rel0" '
    'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>\n</Relationships>\n'
)


class _Count:
    """How far the writing is: told in lines, says it as a share to `tick`."""

    def __init__(self, total, tick):
        self.total, self.tick, self.done = max(total, 1), tick, 0

    def __call__(self, lines):
        self.done += lines
        if self.tick is not None:
            self.tick(min(1.0, self.done / self.total))


def _rows(write, line, table, count):
    """`line` (with a % place for each column) for every row of `table`."""
    for at in range(0, len(table), PIECE):
        block = table[at : at + PIECE]
        write((line * len(block) % tuple(block.ravel().tolist())).encode("ascii"))
        count(len(block))


def write_stl(path, bodies, scale=1.0, tick=None):
    total = sum(len(f) for _n, _p, f in bodies)
    count = _Count(total, tick)
    record = np.dtype([("n", "<f4", 3), ("p", "<f4", (3, 3)), ("a", "<u2")])
    with open(path, "wb") as handle:
        handle.write(b"Fission 180".ljust(80, b"\0") + struct.pack("<I", total))
        for _name, points, facets in bodies:
            points = np.asarray(points, dtype=float) * scale
            for at in range(0, len(facets), PIECE):
                corners = points[facets[at : at + PIECE]]
                normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
                size = np.linalg.norm(normal, axis=1)
                block = np.zeros(len(corners), dtype=record)
                block["n"] = normal / np.where(size > 0, size, 1.0)[:, None]
                block["p"] = corners
                handle.write(block.tobytes())
                count(len(corners))


def write_3mf(path, bodies, unit="millimeter", scale=1.0, tick=None):
    count = _Count(sum(len(p) + len(f) for _n, p, f in bodies), tick)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
        archive.writestr("[Content_Types].xml", _TYPES)
        archive.writestr("_rels/.rels", _RELS)
        with archive.open("3D/3dmodel.model", "w", force_zip64=True) as model:
            text = lambda s: model.write(s.encode("utf-8"))  # noqa: E731
            text(
                '<?xml version="1.0" encoding="UTF-8"?>\n<model unit="%s" xml:lang="en-US" '
                'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">\n'
                ' <metadata name="Application">Fission 180</metadata>\n <resources>\n' % unit
            )
            for number, (name, points, facets) in enumerate(bodies, 1):
                text(
                    '  <object id="%d" type="model" name=%s>\n   <mesh>\n    <vertices>\n'
                    % (number, quoteattr(name))
                )
                _rows(model.write, '<vertex x="%.9g" y="%.9g" z="%.9g"/>\n', points * scale, count)
                text("    </vertices>\n    <triangles>\n")
                _rows(model.write, '<triangle v1="%d" v2="%d" v3="%d"/>\n', facets, count)
                text("    </triangles>\n   </mesh>\n  </object>\n")
            text(" </resources>\n <build>\n")
            for number in range(1, len(bodies) + 1):
                text('  <item objectid="%d"/>\n' % number)
            text(" </build>\n</model>\n")


def write_obj(path, bodies, scale=1.0, tick=None):
    count = _Count(sum(len(p) + len(f) for _n, p, f in bodies), tick)
    before = 0
    with open(path, "wb") as handle:
        handle.write(b"# Fission 180\n")
        for name, points, facets in bodies:
            handle.write(("o %s\n" % " ".join(name.split())).encode("utf-8"))
            _rows(handle.write, "v %.9g %.9g %.9g\n", points * scale, count)
            _rows(handle.write, "f %d %d %d\n", facets + 1 + before, count)
            before += len(points)
