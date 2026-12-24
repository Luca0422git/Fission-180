# SPDX-License-Identifier: LGPL-2.1-or-later
"""From cubes back to a body in real FreeCAD without a window (fission180/voxel_body_core.py, voxel_solid.py; the plan:
docs/fission180/dev/briefs/next-common.md): the smooth mesh and the solid made of a density, first of densities whose
body is known by a formula, then of what the optimizer (shape_opt_core) really gives. Run by
Fission180Tests/unit/test_voxel_body_freecad.py. Prints "voxel start <case>", "voxel ok|BAD <what>", "voxel done <n>".

What is known from elsewhere: volumes by formula; "closed" and the volume of an STL and a 3MF file by print_files_check's
own readers; "no crossing triangles" by crossings.py; the solid's volume as Gmsh's tetrahedra add up to (its mesh file
read here); isValid by OpenCASCADE.

VOXEL_CASES="ball bracket": only these. VOXEL_PICTURES=<folder>: a picture of each body (VTK; needs a display)."""

import math
import os
import shutil
import subprocess
import tempfile
import time

import FreeCAD as App
import numpy as np
import Part

from fission180 import export, voxel_solid, voxelize_core
from fission180 import simulation as sim
from fission180 import voxel_body_core as vb
from fission180.voxel_core import Case, Grid, Options, Problem, VoxelError
from Fission180Tests.headless import print_files_check as files
from Fission180Tests.headless.crossings import crossing

_count = [0]
V = App.Vector


def _print(ok, what):
    _count[0] += 1
    print("\nvoxel %s %s" % ("ok" if ok else "BAD", what), flush=True)


def near(what, elsewhere, found, percent):
    off = 100.0 * (found - elsewhere) / elsewhere
    _print(abs(off) <= percent, "%s: %.6g, elsewhere %.6g (%+.2f %%)" % (what, found, elsewhere, off))


# ------------------------------------------------------------------ what every body must be
def tetrahedra(shape, size):
    """(how many, their volume, each one's quality 0..1, what Gmsh said) of Gmsh's mesh of a shape. Quality: volume
    against that of an even one with the same longest side."""
    folder = tempfile.mkdtemp(prefix="fission180-voxel-")
    try:
        shape.exportBrep(os.path.join(folder, "part.brep"))
        with open(os.path.join(folder, "part.geo"), "w", encoding="ascii") as handle:
            handle.write('Merge "part.brep";\nMesh.CharacteristicLengthMax=%r;\nMesh.Optimize=1;\nMesh.OptimizeNetgen=1;\n'
                         "Mesh.MshFileVersion=2.2;\nMesh 3;\nSave \"part.msh\";\n" % size)
        run = subprocess.run([sim._binary("gmsh"), "-", "part.geo"], cwd=folder, capture_output=True, text=True, timeout=600)
        path = os.path.join(folder, "part.msh")
        if not os.path.exists(path):
            return 0, 0.0, np.zeros(0), run.stdout[-800:] + run.stderr[-400:]
        with open(path, encoding="ascii") as handle:
            lines = handle.read().split("\n")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    at = lines.index("$Nodes")
    points = {int(w[0]): tuple(map(float, w[1:4])) for w in (r.split() for r in lines[at + 2 : at + 2 + int(lines[at + 1])])}
    at = lines.index("$Elements")
    rows = [r.split() for r in lines[at + 2 : at + 2 + int(lines[at + 1])]]
    corners = np.array([[points[int(n)] for n in r[3 + int(r[2]) :]] for r in rows if r[1] == "4"])
    if not len(corners):
        return 0, 0.0, np.zeros(0), run.stdout[-800:]
    a, b, c = (corners[:, k] - corners[:, 0] for k in (1, 2, 3))
    volume = np.abs(np.einsum("ij,ij->i", a, np.cross(b, c))) / 6.0
    longest = np.max([np.linalg.norm(corners[:, i] - corners[:, j], axis=1) for i in range(4) for j in range(i)], axis=0)
    return len(corners), float(volume.sum()), volume * 6 * math.sqrt(2) / longest**3, ""


def curved_volume(shape, size):
    """The volume of Gmsh's mesh of ten-node elements with their middles on the shape, as Static Stress asks for it: each
    element's own curved volume, by a rule of five points that is exact for it. (A cylinder comes out 0.001 % off.)"""
    folder = tempfile.mkdtemp(prefix="fission180-voxel-")
    try:
        shape.exportBrep(os.path.join(folder, "part.brep"))
        with open(os.path.join(folder, "part.geo"), "w", encoding="ascii") as handle:
            handle.write('Merge "part.brep";\nMesh.CharacteristicLengthMax=%r;\nMesh.Optimize=1;\nMesh.OptimizeNetgen=1;\nMesh.ElementOrder=2;\n'
                         "Mesh.MeshSizeFromCurvature=6;\nMesh.MshFileVersion=2.2;\nMesh 3;\nSave \"part.msh\";\n" % size)
        subprocess.run([sim._binary("gmsh"), "-", "part.geo"], cwd=folder, capture_output=True, timeout=600)
        if not os.path.exists(os.path.join(folder, "part.msh")):
            return 0.0
        with open(os.path.join(folder, "part.msh"), encoding="ascii") as handle:
            lines = handle.read().split("\n")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    at = lines.index("$Nodes")
    points = {int(w[0]): tuple(map(float, w[1:4])) for w in (r.split() for r in lines[at + 2 : at + 2 + int(lines[at + 1])])}
    at = lines.index("$Elements")
    rows = [r.split() for r in lines[at + 2 : at + 2 + int(lines[at + 1])]]
    nodes = np.array([[points[int(n)] for n in r[3 + int(r[2]) :]] for r in rows if r[1] == "11"])
    if not len(nodes):
        return 0.0
    ways, whole = np.array([[-1, -1, -1], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float), 0.0
    for place, weight in [((0.25,) * 3, -0.8)] + [(q, 0.45) for q in ((1 / 6,) * 3, (0.5, 1 / 6, 1 / 6), (1 / 6, 0.5, 1 / 6), (1 / 6, 1 / 6, 0.5))]:
        c = (1.0 - sum(place),) + place
        slopes = [(4 * c[i] - 1) * ways[i] for i in range(4)]
        slopes += [4 * (c[i] * ways[j] + c[j] * ways[i]) for i, j in ((0, 1), (1, 2), (0, 2), (0, 3), (2, 3), (1, 3))]  # (Gmsh's order)
        whole += weight / 6.0 * np.linalg.det(np.einsum("kd,ekc->edc", np.array(slopes), nodes)).sum()
    return abs(float(whole))


def sound(name, points, triangles, asked, inside=None, pieces=1):
    """The mesh, by readers and checks of the tests' own."""
    folder = tempfile.mkdtemp(prefix="fission180-voxel-")
    try:
        import Mesh

        mesh = Mesh.Mesh(points[triangles].reshape(-1, 3, 3).tolist())
        for form, ending in (("STL (Binary)", ".stl"), ("3MF", ".3mf")):
            path = os.path.join(folder, "part" + ending)
            export.write_meshes([("Part", mesh)], path, form)
            parts, unit = files.read(path)
            read = parts[0][1]
            holes = files.open_edges(read)
            _print(len(parts) == 1 and holes == 0, "%s: the %s file is closed (%d triangles, %d edges open)" % (
                name, form, len(read), holes))
            near("%s: the %s file's volume" % (name, form), asked, files.volume(read), 1.0)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    found = crossing(points, triangles)
    _print(not found, "%s: no triangle through another (%d)" % (name, len(found)))
    out = vb.printable(points, triangles)
    _print(out["pieces"] == pieces and not out["crossing"], "%s: %d piece(s), thinnest %s mm, %.0f %% needs support" % (
        name, out["pieces"], out["thinnest"] and round(out["thinnest"], 2), 100 * out["overhang"]))
    if inside is not None:
        lo, hi = inside.BoundBox, points
        box = [lo.XMin, lo.YMin, lo.ZMin, lo.XMax, lo.YMax, lo.ZMax]
        off = max(max(box[k] - hi[:, k].min(), hi[:, k].max() - box[k + 3]) for k in range(3))
        _print(off < 0.02, "%s: nothing sticks out of the original (%.4f mm)" % (name, off))


def solid_too(name, made, original, size, step, percent=1.0):
    """The solid, by OpenCASCADE and Gmsh."""
    s = made.shape
    _print(s.isValid() and len(s.Solids) == 1 and s.Solids[0].isClosed(), "%s: one valid solid, %d faces" % (name, len(s.Faces)))
    near("%s: the solid's volume" % name, made.facts["asked"], s.Volume, percent)
    out = s.cut(original).Volume
    _print(out < 1e-4 * s.Volume, "%s: the solid lies in the original (%.4g mm3 outside)" % (name, out))
    many, _volume, quality, said = tetrahedra(s, size)
    _print(many > 0, "%s: Gmsh meshes it, %d tetrahedra %s" % (name, many, said))
    if many:
        # (that mesh has straight edges: round holes become polygons, and there is 1 % too much of it. The strength check's
        # elements are curved, so their volume is what has to be the solid's)
        near("%s: the volume of curved elements" % name, s.Volume, curved_volume(s, size), 0.1)
        # (needles in the solid gave 0.0004 and less. How many are only rather flat depends on the element size asked for
        # here against the size of the facets, so that is told, not judged)
        _print(quality.min() >= 0.001, "%s: the worst tetrahedron %.4f (1: even), %.2f %% under 0.05" % (
            name, quality.min(), 100 * (quality < 0.05).mean()))
    found = made.facts["quality"]
    _print(found is None or found >= voxel_solid.FLAT, "%s: the step's own trial mesh %s" % (name, found))
    # needles, on the solid itself: next to the cubes no edge and no flat facet is tiny
    edge = min(e.Length for e in s.Edges)
    low = min(2 * f.Area / max(e.Length for e in f.Edges) for f in s.Faces)
    _print(edge > 0.03 * step and low > 0.03 * step, "%s: shortest edge %.3f mm, lowest face %.3f mm (cubes %g mm)" % (
        name, edge, low, step))
    print("\nvoxel info %s: solid %.2f mm at most from the mesh" % (name, made.facts["solid_deviation"]), flush=True)


def form_too(name, made, original, must=True):
    """The editable form: FreeCAD's own words about the cage, the finished clay and the part cut from it. must=False: a refusal
    with its reason is right too (thin ribs round kept bodies); what comes out has to be good all the same."""
    from fission180 import form_cage, form_check

    try:
        got = voxel_solid.form(made)
    except VoxelError as exc:
        _print(not must and str(exc).startswith("This body could not be made into a form that can be edited: ") and "Take the solid" in str(exc),
               "%s: no form (%s)" % (name, exc))
        return None
    cage = form_cage.Cage.from_text(got.cage.to_text())  # (as the timeline keeps it)
    _print(cage.is_closed() and not form_check.note(cage), "%s: a closed form of %d faces that does not cross itself" % (
        name, len(cage.faces)))
    s = got.shape
    _print(got.clay.isValid() and s.isValid() and len(s.Solids) == made.facts["pieces"], "%s: a valid part from the form, %d faces" % (
        name, len(s.Faces)))
    near("%s: the form's part's volume" % name, made.facts["asked"], s.Volume, 2.0)
    _print(s.cut(original).Volume < 1e-4 * s.Volume, "%s: the form's part lies in the original" % name)
    # as many holes as the mesh has: the part's own mesh, by Euler
    p, t = s.tessellate(0.05 * made.work.step)
    q, f = vb._whole(np.array([tuple(x) for x in p]), np.array(t))
    e, want = len(np.unique(f)) - len(f) // 2, len(np.unique(made.triangles)) - len(made.triangles) // 2
    _print(e == want, "%s: the form's part has the holes of the mesh (Euler %d, %d)" % (name, e, want))
    # what it is for: a point of the cage deep in the open is pulled out, the form finished and cut again
    from fission180 import form_brep, mesh_distance_core

    work, step = made.work, made.work.step
    walls = work.in_mm(work.around().reshape(-1, 3)).reshape(-1, 3, 3)
    far = np.linalg.norm(mesh_distance_core.nearest(cage.points, walls, 50 * step) - cage.points, axis=1)
    inner = np.array([original.isInside(V(*x), 1e-6, False) for x in cage.points])
    one = int(np.argmax(np.where(inner, far, -1)))
    points = cage.points.copy()
    ring = sorted({k for g in cage.faces if one in g for k in g} - {one})
    way = points[one] - points[ring].mean(axis=0)
    points[one] += step * way / max(np.linalg.norm(way), 1e-9)
    again = voxel_solid.cut(form_brep.shape(cage.copy(points)), made.original, made.volumes, made.facts["pieces"])
    more = abs(again.Volume - s.Volume)
    _print(again.isValid() and 1e-3 * step**3 < more < 60 * step**3,
           "%s: a point pulled by %g mm, cut again: valid, %.3g mm3 of difference" % (name, step, more))
    print("\nvoxel info %s: form %.2f mm on average, %.2f mm at most from the mesh" % (
        name, got.facts["average"], got.facts["largest"]), flush=True)
    return got


def picture(name, made):
    folder = os.environ.get("VOXEL_PICTURES")
    if not folder:
        return
    import vtk
    from vtk.util import numpy_support as ns

    window = vtk.vtkRenderWindow()
    window.SetOffScreenRendering(1)
    window.SetSize(1500, 750)
    p, t = made.shape.tessellate(0.05)
    bodies = [(made.points, made.triangles, False), (np.array([tuple(q) for q in p]), np.array(t), True)]
    for i, (points, triangles, edges) in enumerate(bodies):
        data, places, cells = vtk.vtkPolyData(), vtk.vtkPoints(), vtk.vtkCellArray()
        places.SetData(ns.numpy_to_vtk(np.asarray(points, float), deep=1))
        rows = np.column_stack([np.full(len(triangles), 3), triangles]).astype(np.int64).ravel()
        cells.SetCells(len(triangles), ns.numpy_to_vtkIdTypeArray(rows, deep=1))
        data.SetPoints(places)
        data.SetPolys(cells)
        mapper, actor, view = vtk.vtkPolyDataMapper(), vtk.vtkActor(), vtk.vtkRenderer()
        mapper.SetInputData(data)
        actor.SetMapper(mapper)
        actor.GetProperty().SetColor(0.62, 0.68, 0.75)
        actor.GetProperty().SetInterpolationToFlat()
        actor.GetProperty().SetEdgeVisibility(edges)
        view.AddActor(actor)
        view.SetBackground(1, 1, 1)
        view.SetViewport(i / 2, 0, (i + 1) / 2, 1)
        window.AddRenderer(view)
        camera = view.GetActiveCamera()
        camera.SetPosition(1, -1.6, 0.9)
        camera.SetFocalPoint(0, 0, 0)
        camera.SetViewUp(0, 0, 1)
        camera.ParallelProjectionOn()
        view.ResetCamera()
        camera.Zoom(1.3)
    window.Render()
    grab, write = vtk.vtkWindowToImageFilter(), vtk.vtkPNGWriter()
    grab.SetInput(window)
    grab.ReadFrontBufferOff()
    write.SetFileName(os.path.join(folder, name + ".png"))
    write.SetInputConnection(grab.GetOutputPort())
    write.Write()


# ------------------------------------------------------------------ bodies known by a formula
def in_box(name, far, size, want, element, **more):
    original = Part.makeBox(*size)
    grid = Grid((0, 0, 0), 1.0, size)
    density = (far(grid.centers()) < 0).astype(float)
    made = voxel_solid.solid(grid, density, original, volume=want, **more)
    sound(name, made.points, made.triangles, made.facts["asked"], original)
    solid_too(name, made, original, element, 1.0)
    picture(name, made)
    return made


def check_ball():
    want = 4.0 / 3.0 * math.pi * 1000
    made = in_box("ball", lambda q: np.linalg.norm(q - 15.3, axis=-1) - 10, (30, 30, 30), want, 3.0)
    near("ball: against 4/3 pi r^3", want, made.shape.Volume, 1.0)
    middle = made.shape.CenterOfMass
    _print((middle - V(15.3, 15.3, 15.3)).Length < 0.1, "ball: its middle is where it was (%.3f mm off)" % (
        middle - V(15.3, 15.3, 15.3)).Length)


def check_ring():
    def ring(q):
        c = q - np.array([20.2, 20.1, 8.3])
        return np.hypot(np.hypot(c[..., 0], c[..., 1]) - 13, c[..., 2]) - 4

    want = 2 * math.pi**2 * 13 * 16
    made = in_box("ring", ring, (40, 40, 16), want, 3.0)
    s = made.shape
    _print(len(s.Vertexes) - len(s.Edges) + len(s.Faces) == 0, "ring: one hole through it (Euler)")
    # turning it round its axis: a ring's moment of inertia is m (R^2 + 3/4 r^2)
    about = s.Solids[0].MatrixOfInertia
    near("ring: moment of inertia", want * (13**2 + 0.75 * 16), about.A33, 3.0)


def check_gyroid():
    def far(q):
        s, c = np.sin(q * math.pi / 12), np.cos(q * math.pi / 12)
        v = s[..., 0] * c[..., 1] + s[..., 1] * c[..., 2] + s[..., 2] * c[..., 0]
        return np.abs(v) - 0.62

    grid = Grid((0, 0, 0), 1.0, (24, 24, 24))
    want = float((far(grid.centers()) < 0).sum())
    made = in_box("gyroid", far, (24, 24, 24), want, 3.0, faces=5000)
    _print(made.facts["pieces"] == 1 and made.facts["hollows"] == 0, "gyroid: one piece, no closed hollow")


# ------------------------------------------------------------------ a bracket with bolt holes
def bracket_shape():
    s = Part.makeBox(80, 40, 80).cut(Part.makeBox(80, 42, 80, V(14, -1, 14)))
    for y in (10, 30):
        s = s.cut(Part.makeCylinder(4, 20, V(-3, y, 62), V(1, 0, 0)))
    return s.cut(Part.makeCylinder(6, 20, V(60, 20, -3)))


def round_faces(shape):
    return [f for f in shape.Faces if isinstance(f.Surface, Part.Cylinder)]


def holes_kept(name, made, original):
    """Each hole of the original is there as one round face of its size and place, all round, over its whole depth."""
    faces = round_faces(made.shape)
    for hole in round_faces(original):
        same = [f for f in faces if abs(f.Surface.Radius - hole.Surface.Radius) < 1e-9 and
                f.Surface.Axis.cross(hole.Surface.Axis).Length < 1e-9 and
                (f.Surface.Center - hole.Surface.Center).cross(hole.Surface.Axis).Length < 1e-6]
        _print(len(same) == 1 and abs(same[0].Area - hole.Area) < 1e-3 * hole.Area,
               "%s: hole of radius %g: %d round face, %.2f of %.2f mm2" % (
                   name, hole.Surface.Radius, len(same), sum(f.Area for f in same), hole.Area))
    _print(made.facts["keep_deviation"] < 0.02, "%s: the kept faces, %.5f mm off in the mesh" % (name, made.facts["keep_deviation"]))


def check_bracket():
    from Fission180Tests.unit.test_voxel_body_core import bracket

    original = bracket_shape()
    grid, density, _inside, _holes, known = bracket(2.0)
    made = voxel_solid.solid(grid, density, original, round_faces(original), known=known)
    sound("bracket", made.points, made.triangles, made.facts["asked"], original)
    solid_too("bracket", made, original, 4.0, 2.0)
    holes_kept("bracket", made, original)
    form_too("bracket", made, original)
    picture("bracket", made)


def check_bush():
    """A volume to keep (a bush round a hole) at the end of an arm."""
    hole = Part.makeCylinder(5, 12, V(45, 15, -1))
    original = Part.makeBox(60, 30, 10).cut(hole)
    bush = Part.makeCylinder(8, 10, V(45, 15, 0)).cut(hole)
    grid, filled = voxelize_core.voxelize(*voxel_solid.mesh_of(original, 1.0), 1.0)
    q = grid.centers()
    density = ((np.hypot(q[..., 1] - 15, q[..., 2] - 5) < 3.4) & (q[..., 0] < 44) & (filled >= 0.5)).astype(float)
    # (by hand: an arm of 3.4 round from the wall to the bush, and the bush; its cubes hold 12 % less than the round arm)
    want = bush.Volume + math.pi * 3.4**2 * (45 - math.sqrt(64 - 3.4**2 / 2))
    made = voxel_solid.solid(grid, density, original, [bush], volume=want)
    sound("bush", made.points, made.triangles, made.facts["asked"], original)
    solid_too("bush", made, original, 2.0, 1.0)
    left = bush.cut(made.shape).Volume
    _print(left < 1e-6 * bush.Volume, "bush: all of it is in the solid (%.3g mm3 missing)" % left)
    # (the volume was asked for; that the arm got it, evenly, was not)
    for x in (10.0, 20.0, 30.0):
        cut = Part.Face(made.shape.slice(V(1, 0, 0), x))
        near("bush: the arm's section at x = %g" % x, math.pi * 3.4**2, cut.Area, 4.0)
    picture("bush", made)


def check_bosses():
    """Generative Design's case: a free space round a tool, two bosses to keep whose holes are also the space's holes."""
    ends = (V(0, 0, 0), V(60, 0, 0))
    hole = [Part.makeCylinder(4, 30, at - V(0, 0, 10)) for at in ends]
    bosses = [Part.makeCylinder(8, 10, at).cut(h) for at, h in zip(ends, hole)]
    tool = Part.makeCylinder(6, 40, V(30, 0, -10))
    space = Part.makeBox(88, 28, 18, V(-14, -14, -4)).cut(hole[0].fuse([hole[1], tool]))
    h = 1.6
    grid = Grid((-15, -16, -5), h, (57, 20, 13))
    q = grid.centers()
    bent = 9 * np.sin(np.pi * np.clip(q[..., 0] / 60, 0, 1))
    far = np.hypot(np.abs(q[..., 1]) - bent, q[..., 2] - 5) - 3.5
    density = np.clip(0.5 - far / 2, 0, 1) * ((q[..., 0] > -8) & (q[..., 0] < 68))
    known = voxelize_core.fill(grid, *map(np.array, voxel_solid.mesh_of(space, h))) >= 0.5
    made = voxel_solid.solid(grid, np.where(known, density, 0.0), space, bosses, known=known)
    sound("bosses", made.points, made.triangles, made.facts["asked"], space)
    solid_too("bosses", made, space, 3.0, h)
    left = sum(b.cut(made.shape).Volume for b in bosses)
    _print(left < 1e-6 * bosses[0].Volume, "bosses: both are whole (%.3g mm3 missing)" % left)
    _print(made.shape.common(tool).Volume < 1e-6, "bosses: nothing in the tool's way")
    s = made.shape
    holes = [f for f in round_faces(s) if abs(f.Surface.Radius - 4) < 1e-9]
    _print(len(holes) == 2 and all(abs(f.Area - 80 * math.pi) < 0.01 for f in holes), "bosses: both holes, round, %d faces" % len(holes))
    form_too("bosses", made, space, must=False)
    picture("bosses", made)


# ------------------------------------------------------------------ what the optimizer gives
def optimized(problem, **options):
    from fission180 import shape_opt_core

    return shape_opt_core.optimize(problem, Options(**options))


def check_beam():
    """A cantilever: a block held at one end, pulled down at the other, 30 % of it left."""
    size = (48, 12, 24)
    grid = Grid((0, 0, 0), 1.0, size)
    at = grid.nodes()
    tip = np.flatnonzero((at[:, 0] == 48) & (np.abs(at[:, 1] - 6) <= 2) & (np.abs(at[:, 2] - 12) <= 2))
    case = Case("tip").push(tip, (0, 0, -100)).hold(np.flatnonzero(at[:, 0] == 0))
    problem = Problem(grid, np.ones(size, bool), cases=[case])
    result = optimized(problem, part=0.3, mirror=(False, True, False))
    original = Part.makeBox(*size)
    want = 0.3 * 48 * 12 * 24
    made = voxel_solid.solid(grid, result.density, original, volume=want, known=problem.solid)
    sound("beam", made.points, made.triangles, want, original)
    solid_too("beam", made, original, 3.0, 1.0)
    middle = made.shape.CenterOfMass
    _print(abs(middle.y - 6) < 0.05, "beam: as mirrored as asked for (middle %.3f mm off)" % abs(middle.y - 6))
    form_too("beam", made, original)
    picture("beam", made)


def check_wall():
    """The bracket, really optimized: held in its two back holes, pulled at the foot's hole."""
    original = bracket_shape()
    points, triangles = voxel_solid.mesh_of(original, 2.0)
    grid, filled = voxelize_core.voxelize(points, triangles, 2.0)
    solid = filled >= 0.5
    holes = round_faces(original)
    keep = np.zeros(grid.shape, bool)
    nodes = []
    for hole in holes:
        p, t = voxel_solid.mesh_of(hole, 2.0)
        keep |= voxelize_core.near(grid, p, t, 3.0) & solid
        nodes.append(voxelize_core.face_nodes(grid, p, t, solid) + (hole.Surface.Radius,))
    case = Case("pull")
    for own, shares, radius in nodes:
        if radius > 5:
            case.push(own, (0, 0, -500), shares)
        else:
            case.hold(own)
    result = optimized(Problem(grid, solid, keep, cases=[case]), part=0.35, mirror=(False, True, False))
    made = voxel_solid.solid(grid, result.density, original, holes, known=solid)
    sound("wall", made.points, made.triangles, made.facts["asked"], original)
    solid_too("wall", made, original, 4.0, 2.0)
    holes_kept("wall", made, original)
    near("wall: the share asked for", 0.35 * original.Volume, made.shape.Volume, 3.0)
    form_too("wall", made, original)
    picture("wall", made)


def check_slit():
    """A body of Generative Design (2026-12-23, fixtures/slit_body.npz: what the optimizer gave) with a slit two cubes wide in
    its side: once it closed to a knife's cut and the body was refused; then, with the slit filled, a skin of 0.1 mm stood
    beside a kept block."""
    with np.load(os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "slit_body.npz")) as data:
        density, known, volume = data["density"] / 1000.0, data["known"], float(data["volume"])
        grid = Grid(data["origin"], float(data["step"]), density.shape)
        shapes = []
        for name in ("shape", "keep0", "keep1"):
            shapes.append(Part.Shape())
            shapes[-1].importBrepFromString(data[name].tobytes().decode("ascii"))
    original, keep = shapes[0].Solids[0], [s.Solids[0] for s in shapes[1:]]
    made = voxel_solid.solid(grid, density, original, keep=keep, volume=volume, known=known)
    _print(made.facts["tries"] == 1 and not made.facts["needles"], "slit: clean at the first try (%d, %r)" % (
        made.facts["tries"], made.facts["needles"]))
    solid_too("slit", made, original, 4.0, grid.step)
    _print(voxel_solid.NARROW_PLACE not in made.facts["notes"], "slit: nothing to say of a clean skin (%s)" % made.facts["notes"])
    real = voxel_solid._sizes

    def strip(*args):
        found = real(*args)
        found.words = "a strip of a face"
        return found

    voxel_solid._sizes = strip
    try:
        made = voxel_solid.solid(grid, density, original, keep=keep, volume=volume, known=known)
    finally:
        voxel_solid._sizes = real
    _print(made.facts["notes"].count(voxel_solid.NARROW_PLACE) == 1, "a narrow place that no try is without: the person hears of it (%s)" % made.facts["notes"])


def check_folded():
    """The bracket whose first solid went through itself (Shape Optimization, 2026-12-23: OpenCASCADE called it valid, Gmsh and
    Netgen could not mesh it; fixtures/folded_bracket.npz, what the optimizer gave), and that such a solid is seen."""
    original = Part.makeBox(80, 40, 20).fuse(Part.makeBox(20, 40, 80)).removeSplitter()
    for y, z in ((10, 35), (30, 35), (10, 68), (30, 68)):
        original = original.cut(Part.makeCylinder(3.5, 20, V(0, y, z), V(1, 0, 0)))
    original = original.cut(Part.makeCylinder(6, 20, V(65, 20, 0)))
    with np.load(os.path.join(os.path.dirname(os.path.dirname(__file__)), "fixtures", "folded_bracket.npz")) as data:
        density, known = data["density"] / 1000.0, data["solid"]
        grid = Grid(data["origin"], float(data["step"]), density.shape)
    made = voxel_solid.solid(grid, density, original, round_faces(original), known=known)
    solid_too("folded", made, original, 4.0, 2.5)
    holes_kept("folded", made, original)
    # a groove that stops 0.01 mm before the edge of a block: no short edge, but Gmsh has to squeeze through
    block = Part.makeBox(20, 20, 20)
    prism = Part.Face(Part.makePolygon([V(5, 0.01, 21), V(3, 8, 21), V(7, 8, 21), V(5, 0.01, 21)])).extrude(V(0, 0, -5))
    _print(voxel_solid.flaw(block.cut(prism), 2.0) == "a strip of a face", "a groove next to an edge is seen")
    _print(voxel_solid.flaw(block.cut(prism.translated(V(0, 1, 0))), 2.0) == "", "one a mm away is no flaw")
    # a ball with one corner pushed out through the far side: every program but ours calls it a fine solid
    corners = [np.array([(sx, 0, 0), (0, sy, 0), (0, 0, sz)][:: sx * sy * sz], dtype=float)
               for sx in (1, -1) for sy in (1, -1) for sz in (1, -1)]
    for _ in range(2):
        corners = [np.array(k) for x, y, z in corners for u, v, w in [((x + y) / 2, (y + z) / 2, (z + x) / 2)]
                   for k in ((x, u, w), (u, y, v), (w, v, z), (u, v, w))]
    corners = np.round(np.array(corners) / np.linalg.norm(corners, axis=2)[:, :, None] * 10.0, 6)
    p, t = vb._whole([tuple(q) for q in corners.reshape(-1, 3)], np.arange(3 * len(corners)).reshape(-1, 3))
    _print(voxel_solid.flaw(voxel_solid._facetted(p, t), 2.0) == "", "a ball of facets: no flaw")
    p = p.copy()
    p[int(np.argmax(p[:, 0]))] *= -1.4
    through = voxel_solid._facetted(p, t)
    _print(through.isValid() and voxel_solid.flaw(through, 2.0) == "it goes through itself",
           "a solid that goes through itself is seen (isValid: %s, %s)" % (through.isValid(), voxel_solid.flaw(through, 2.0)))
    one_more_size(made)


def one_more_size(made):
    """Everything spent on facets of one size, and an element with nothing in it is left: the next size has its turn, once.
    `made`: a body to do it with; only the word on the first solid's elements is ours, the solids are really cut."""
    own = voxel_solid._one_solid, voxel_solid.worst_element
    work, sizes = made.work, []

    def one(work, shape, volumes, facts, faces, size, tell):
        sizes.append(size)
        if len(sizes) == 1:
            out = own[0](work, shape, volumes, facts, faces, size, tell)
            work.spent = work.most  # (as if the mending had taken it all)
            return out
        return own[0](work, shape, volumes, facts, faces, size, tell)

    def flat_first(shape, step):
        return 5e-15 if len(sizes) == 1 else own[1](shape, step)

    voxel_solid._one_solid, voxel_solid.worst_element = one, flat_first
    try:
        best = voxel_solid._sizes(work, made.original, made.volumes, made.facts, voxel_solid.FACES, lambda _part: None, 0.0)
        _print(sizes == [1.0, 0.88], "the first solid is flat and all is spent: one more size (%s)" % sizes)
        _print(best.shape is not None and best.good and best.tries == 2 and work.most == 2 * voxel_solid.SPENT,
               "the second one is taken: sound, worst element %r" % best.quality)
        _print(best.shape is not None and abs(best.shape.Volume / made.shape.Volume - 1.0) < 0.01, "and it is the same body")
        # flat again: no third one, the time is limited
        del sizes[:]
        voxel_solid._one_solid = lambda work, *_a: (sizes.append(_a[4]), setattr(work, "spent", work.most), (made.shape, ""))[2]
        voxel_solid.worst_element = lambda _shape, _step: 5e-15
        best = voxel_solid._sizes(work, made.original, made.volumes, made.facts, voxel_solid.FACES, lambda _part: None, 0.0)
        _print(sizes == [1.0, 0.88] and best.flat, "flat again: it stops there (%s)" % sizes)
    finally:
        voxel_solid._one_solid, voxel_solid.worst_element = own


# ------------------------------------------------------------------ trying to break it
def check_break():
    grid, block = Grid((0, 0, 0), 1.0, (20, 20, 20)), Part.makeBox(20, 20, 20)
    try:
        voxel_solid.solid(grid, np.zeros(grid.shape), block)
        _print(False, "empty: refused")
    except VoxelError as exc:
        _print("Nothing is left" in str(exc), "empty: refused (%s)" % exc)
    # all of it: the original again
    made = voxel_solid.solid(grid, np.ones(grid.shape), block)
    _print(len(made.shape.Faces) == 6 and abs(made.shape.Volume - 8000) < 1e-6, "all of it: the block again, %d faces" % len(made.shape.Faces))
    # a plate of one cube, with a hole eaten into it
    grid = Grid((0, 0, 0), 1.0, (30, 20, 1))
    q = grid.centers()
    hole = np.hypot(q[..., 0] - 15, q[..., 1] - 10) > 5
    plate = Part.makeBox(30, 20, 1)
    made = voxel_solid.solid(grid, hole.astype(float), plate, volume=600 - 25 * math.pi)
    sound("plate", made.points, made.triangles, 600 - 25 * math.pi, plate)
    solid_too("plate", made, plate, 2.0, 1.0)
    # a tiny face to keep, off in a corner where the density says nothing: it stays, and it is told
    grid = Grid((0, 0, 0), 1.0, (20, 20, 20))
    density = np.zeros(grid.shape)
    density[:, :, :6] = 1.0
    studs = block.fuse(Part.makeBox(1, 1, 1, V(3, 3, 20)))
    tiny = [f for f in studs.Faces if abs(f.Area - 1) < 1e-9 and f.CenterOfMass.z > 20.9]
    made = voxel_solid.solid(grid, density, studs, tiny)
    _print(made.facts["pieces"] == 2 and any("2 pieces" in n for n in made.facts["notes"]),
           "a kept face nothing holds: said (%s)" % made.facts["notes"])
    # far away and big: 5 m, 20 m off
    far = V(20000, -30000, 8000)
    big = Part.makeBox(5000, 2000, 2000, far)
    grid, filled = voxelize_core.voxelize(*voxel_solid.mesh_of(big, 125.0), 125.0)
    c = grid.centers() - np.array([far.x, far.y + 1000, far.z + 1000])
    made = voxel_solid.solid(grid, (np.hypot(c[..., 1], c[..., 2]) < 700).astype(float), big, volume=math.pi * 700**2 * 5000)
    sound("big", made.points, made.triangles, math.pi * 700**2 * 5000, big)
    solid_too("big", made, big, 300.0, 125.0)
    # small: a part of 2 mm
    small = Part.makeBox(2, 1, 1)
    grid = Grid((0, 0, 0), 0.05, (40, 20, 20))
    c = grid.centers()
    made = voxel_solid.solid(grid, (np.hypot(c[..., 1] - 0.5, c[..., 2] - 0.5) < 0.35).astype(float), small, volume=math.pi * 0.35**2 * 2)
    sound("small", made.points, made.triangles, math.pi * 0.35**2 * 2, small)
    solid_too("small", made, small, 0.15, 0.05)


def check_unit():
    """The unit tests that need SciPy, in FreeCAD's Python."""
    import unittest

    from Fission180Tests.unit import test_voxel_body_core, test_voxelize_core

    for module in (test_voxelize_core, test_voxel_body_core):
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        out = unittest.TextTestRunner(verbosity=0).run(suite)
        for test, why in out.failures + out.errors:
            _print(False, "%s: %s" % (test, why.replace("\n", " | ")))
        _print(out.testsRun > 10 and not out.skipped, "%s: %d tests" % (module.__name__, out.testsRun))


CASES = {
    "ball": check_ball, "ring": check_ring, "gyroid": check_gyroid, "bracket": check_bracket, "bush": check_bush,
    "bosses": check_bosses, "folded": check_folded, "slit": check_slit, "beam": check_beam, "wall": check_wall, "break": check_break, "unit": check_unit,
}


# (the ones every run does; each of them stands for a kind: round holes that stay, bodies that stay, a solid folded into itself)
STANDING = ("bracket", "bosses", "folded")


def main(names=None):
    names = names or os.environ.get("VOXEL_CASES", "").split()
    if not names and os.environ.get("FISSION180_LONG") != "1":
        names = STANDING
        print("\nvoxel skipped %s (FISSION180_LONG=1 runs them)" % " ".join(n for n in CASES if n not in names), flush=True)
    for name in names or CASES:
        print("\nvoxel start %s" % name, flush=True)
        began = time.perf_counter()
        try:
            CASES[name]()
        except Exception:
            import traceback

            _print(False, "%s: %s" % (name, traceback.format_exc().replace("\n", " | ")))
        print("\nvoxel took %s %.0f s" % (name, time.perf_counter() - began), flush=True)
    print("\nvoxel done %d" % _count[0], flush=True)
