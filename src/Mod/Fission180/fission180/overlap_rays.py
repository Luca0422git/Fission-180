# SPDX-License-Identifier: LGPL-2.1-or-later
"""How much two solids overlap, counted along rays: for pairs OpenCASCADE's boolean cannot be
trusted with. No Qt.

A screw in its nut (a jar and its lid, 2026-12-22): the flanks of two threads of one pitch
nearly coincide for turns on end, and `common` answered "nothing" for threads that reached 0.7
mm into each other, or a negative volume, after two to three seconds each time; an interference
check then said that a lid fits that cannot be screwed on.

Here both solids are meshed finely and looked at along a grid of parallel rays: where a ray is
inside both, they overlap. No surfaces are crossed with each other, so nearly coincident ones
are no different from others. The volume agrees with the kernel's, where that is right, within
0.1 % (553.7 and 576.6 mm3 against 554.1 and 576.8); what is less deep than the mesh is fine
(DEEP) is not seen as an overlap.
"""

import FreeCAD as App
from .i18n import tr

FINE = 0.01  # mm: how far the meshes may lie off the surfaces
ANGLE = 0.25  # radians from one triangle to the next, at most
DEEP = 0.03  # mm along the ray: less is the meshes' roughness, no overlap
RAYS = 350  # along the longer side of the box both solids are in
COLUMNS = 60  # the same for the shape that shows where they overlap


def two_threads(a, b):
    """Do both solids have faces that wind round (threads, coils) in the box they share?"""
    from . import kernel_limit

    box = a.BoundBox.intersected(b.BoundBox)
    return all(
        any(
            face.Surface.TypeId == "Part::GeomBSplineSurface"
            and face.BoundBox.intersect(box)
            and kernel_limit.winds(face)
            for face in shape.Faces
        )
        for shape in (a, b)
    )


def is_columns(shape):
    """Is this one of overlap()'s shapes (columns side by side, not places of their own)?"""
    solids = shape.Solids
    if len(solids) < 2 or any(len(s.Faces) != 6 for s in solids):
        return False
    sizes = [(s.BoundBox.XLength, s.BoundBox.YLength) for s in solids]
    return all(abs(x - sizes[0][0]) < 1e-9 and abs(y - sizes[0][0]) < 1e-9 for x, y in sizes)


def _triangles(shape, fine):
    """(tessellate alone asks for 3 degrees at most from one triangle to the next here: a long screw in its nut did
    not come back in minutes, 2026-12-29. OpenCASCADE's mesher keeps to the distance only at the places it looks at,
    so it is told a third of it.)"""
    import MeshPart
    import numpy as np

    shape = shape.copy()
    MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.3 * fine, AngularDeflection=ANGLE, Relative=False)
    points, faces = shape.tessellate(fine)  # (what is there now)
    points = np.array([(p.x, p.y, p.z) for p in points], dtype=float)
    return points[np.array(faces, dtype=int)]


def _crossings(triangles, x0, y0, cell, nx, ny):
    """(ray numbers, heights, +1 where the ray enters the solid and -1 where it leaves it)."""
    import numpy as np

    x = (triangles[:, :, 0] - x0) / cell
    y = (triangles[:, :, 1] - y0) / cell
    z = triangles[:, :, 2]
    i0 = np.clip(np.ceil(x.min(1)), 0, nx).astype(int)
    i1 = np.clip(np.floor(x.max(1)), -1, nx - 1).astype(int)
    j0 = np.clip(np.ceil(y.min(1)), 0, ny).astype(int)
    j1 = np.clip(np.floor(y.max(1)), -1, ny - 1).astype(int)
    wide = np.maximum(i1 - i0 + 1, 0)
    count = wide * np.maximum(j1 - j0 + 1, 0)
    used = count.nonzero()[0]
    which = np.repeat(used, count[used])  # every triangle with every ray of its box
    before = np.repeat(np.cumsum(count[used]) - count[used], count[used])
    offset = np.arange(len(which)) - before
    i = i0[which] + offset % wide[which]
    j = j0[which] + offset // wide[which]
    x, y, z = x[which], y[which], z[which]
    twice = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    ok = np.abs(twice) > 1e-14  # (a triangle that stands upright)
    x, y, z, i, j, twice = x[ok], y[ok], z[ok], i[ok], j[ok], twice[ok]
    b = ((i - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (j - y[:, 0])) / twice
    c = ((x[:, 1] - x[:, 0]) * (j - y[:, 0]) - (i - x[:, 0]) * (y[:, 1] - y[:, 0])) / twice
    a = 1.0 - b - c
    hit = (a >= 0) & (b >= 0) & (c >= 0)
    height = a * z[:, 0] + b * z[:, 1] + c * z[:, 2]
    return (j * nx + i)[hit], height[hit], np.where(twice[hit] > 0, -1, 1)


def _shared(pair, box, rays):
    """(cell, x0, y0, nx, ray numbers, from, to): the stretches of the rays inside both."""
    import numpy as np

    cell = max(box.XLength, box.YLength) / float(rays)
    # (off the round numbers, where edges of drawn parts lie)
    x0, y0 = box.XMin + 0.3819 * cell, box.YMin + 0.2764 * cell
    nx, ny = max(1, int(box.XLength / cell)), max(1, int(box.YLength / cell))
    ray, height, first, second = [], [], [], []
    for k, triangles in enumerate(pair):
        r, z, s = _crossings(triangles, x0, y0, cell, nx, ny)
        ray.append(r)
        height.append(z)
        first.append(s if k == 0 else 0 * s)
        second.append(s if k == 1 else 0 * s)
    ray, height = np.concatenate(ray), np.concatenate(height)
    order = np.lexsort((height, ray))
    ray, height = ray[order], height[order]
    in_first = np.cumsum(np.concatenate(first)[order])
    in_second = np.cumsum(np.concatenate(second)[order])
    if not len(ray) or in_first[-1] or in_second[-1]:
        raise ValueError(tr("a mesh is not closed"))
    both = (in_first[:-1] > 0) & (in_second[:-1] > 0) & (ray[1:] == ray[:-1])
    return cell, x0, y0, nx, ray[:-1][both], height[:-1][both], height[1:][both]


def overlap(a, b, fine=FINE, meshes=None, deep=DEEP):
    """(volume, shape): how much the solids a and b share, and columns that show where (a
    compound of boxes: their own volume is only near it). (0.0, None) when they do not
    overlap by more than `deep`. meshes: their triangles (n, 3, 3), when they are there already."""
    import Part

    box = a.BoundBox.intersected(b.BoundBox)
    if not box.isValid() or min(box.XLength, box.YLength) <= 1e-9:
        return 0.0, None
    pair = meshes or [_triangles(shape, fine) for shape in (a, b)]
    cell, _x, _y, _n, _ray, low, high = _shared(pair, box, RAYS)
    if not len(low) or float((high - low).max()) < deep:
        return 0.0, None
    volume = float((high - low).sum()) * cell * cell
    boxes = []
    cell, x0, y0, nx, ray, low, high = _shared(pair, box, COLUMNS)
    for k in range(len(ray)):
        if high[k] - low[k] >= deep / 3.0:
            x, y = x0 + (ray[k] % nx) * cell, y0 + (ray[k] // nx) * cell
            corner = App.Vector(x - cell / 2.0, y - cell / 2.0, float(low[k]))
            boxes.append(Part.makeBox(cell, cell, float(high[k] - low[k]), corner))
    return volume, Part.Compound(boxes) if boxes else None
