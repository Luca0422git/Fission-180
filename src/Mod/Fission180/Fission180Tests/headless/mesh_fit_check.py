# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Prismatic, fits the round areas (known issue "Convert Mesh (Prismatic) merges
flat faces only", fission180/mesh_fit.py), in real FreeCAD without a window. Each part is made
with FreeCAD, exported as an STL file (single precision, as a CAD program writes it), read
back and converted; the answer is checked against the part itself:

  plate    a plate with a 4 x 3 grid of blind holes: 18 flat faces and 12 cylinders of radius
           1.5 (the old Prismatic: hundreds of thin flat faces)
  turned   a turned part: shaft, step, chamfer and tip cones, a round fillet in the step's
           corner, a bore: 3 planes, 3 cylinders, 2 cones, 1 torus
  bracket  an L bracket with an inside fillet, two rounded corners, two holes and a cross
           hole: 8 planes and 6 cylinders
  domes    a plate with 12 half-sphere domes: 12 spheres
  scan     the plate meshed finely and evenly (as a scanner gives it), every point moved by
           noise (0.01 mm): still 12 cylinders of the right radius, a valid solid
  turned scan  the turned part in small triangles (0.6 mm) moved by noise (0.01 mm): its
           cylinders and cones stay (seam crossings next to near-flat triangles sew)
  partial  one region whose face cannot be made becomes triangles alone; the rest stays fitted
  organic  Organic: a free-form top becomes one smooth B-spline face; a scanned ellipsoid
           smooth patches
  cancel   stopped (Cancel): nothing converted, said in words
  flat     fit=False (the reading of a mesh for a rebuild): the flat faces, as before
  feature  Convert Mesh as a timeline step (ConvertMeshFeature) gives the fitted solid; one
           of a design converted before (FitRound off) keeps its flat faces

Every result must be one valid closed solid whose volume is the part's within 0.1 % (fitted
round faces follow the true surface; the mesh's own volume is off by its facets' sag).
Fission180Tests/unit/test_mesh_fit_freecad.py runs it:

    freecadcmd -c "from Fission180Tests.headless import mesh_fit_check as c; c.main()"
"""

import math
import os
import tempfile

from Fission180Tests.headless import work_clock

CASES = []


def case(fn):
    CASES.append(fn)
    return fn


def _bad(text):
    print("[Fission 180] mesh fit BAD %s" % text, flush=True)


def _say(text):
    print("[Fission 180] mesh fit %s" % text, flush=True)


# -- the parts ---------------------------------------------------------------------------------
def plate():
    from Fission180Tests.headless import mesh_tools

    return mesh_tools.dot_plate("holes", grid=(4, 3))


def domes():
    from Fission180Tests.headless import mesh_tools

    return mesh_tools.dot_plate("domes", grid=(4, 3))


def turned():
    import FreeCAD as App
    import Part

    V = App.Vector
    profile = [V(0, 0, 0), V(10, 0, 0), V(10, 0, 18), V(8, 0, 20), V(6, 0, 20), V(6, 0, 35)]
    profile += [V(3, 0, 40), V(0, 0, 40), V(0, 0, 0)]
    shape = Part.Face(Part.makePolygon(profile)).revolve(V(0, 0, 0), V(0, 0, 1), 360)
    if shape.ShapeType != "Solid":
        shape = Part.Solid(Part.Shell(shape.Faces))
    corner = [
        e
        for e in shape.Edges
        if abs(e.BoundBox.ZMin - 20) < 1e-6
        and abs(e.BoundBox.ZMax - 20) < 1e-6
        and abs(e.BoundBox.XMax - 6) < 1e-6
    ]
    shape = shape.makeFillet(1.5, corner)
    return shape.cut(Part.makeCylinder(2, 50, V(0, 0, -5))).removeSplitter()


def bracket():
    import FreeCAD as App
    import Part

    V = App.Vector
    shape = Part.makeBox(60, 40, 6).fuse(Part.makeBox(6, 40, 40)).removeSplitter()

    def edges(x, z_min=None, tall=False):
        out = []
        for e in shape.Edges:
            b = e.BoundBox
            if abs(b.XMin - x) > 1e-6 or abs(b.XMax - x) > 1e-6:
                continue
            if tall and b.ZMax - b.ZMin > 5:
                out.append(e)
            elif z_min is not None and abs(b.ZMin - z_min) < 1e-6 and abs(b.ZMax - z_min) < 1e-6:
                out.append(e)
        return out

    shape = shape.makeFillet(5, edges(6, z_min=6))
    shape = shape.makeFillet(4, edges(60, tall=True))
    for x, y in ((35, 12), (35, 28)):
        shape = shape.cut(Part.makeCylinder(3, 20, V(x, y, -5)))
    shape = shape.cut(Part.makeCylinder(4, 20, V(-5, 20, 25), V(1, 0, 0)))
    return shape.removeSplitter()


def bump():
    """A plate whose top is a free-form surface (a smooth hill), with a round hole."""
    import FreeCAD as App
    import Part

    V = App.Vector
    xs = [-2 + 44.0 * i / 20 for i in range(21)]
    grid = [
        [V(x, y, 7 + 2.5 * math.exp(-((x - 24) ** 2 + (y - 22) ** 2) / 80.0)) for y in xs]
        for x in xs
    ]
    top = Part.BSplineSurface()
    top.interpolate(grid)
    shape = Part.makeBox(40, 40, 15).cut(Part.Face(top).extrude(V(0, 0, 20)))
    return shape.cut(Part.makeCylinder(3, 30, V(8, 8, -5))).removeSplitter()


def ellipsoid():
    import FreeCAD as App
    import Part

    m = App.Matrix()
    m.scale(1.0, 0.7, 0.5)
    return Part.makeSphere(10).transformGeometry(m)


def _stl(shape, linear=0.02, angular=0.3, max_length=None, noise=0.0, seed=7):
    """The part as an STL file read back (single precision), optionally with noise."""
    import Mesh
    import MeshPart

    if max_length:
        mesh = MeshPart.meshFromShape(Shape=shape, MaxLength=max_length)
    else:
        mesh = MeshPart.meshFromShape(
            Shape=shape, LinearDeflection=linear, AngularDeflection=angular
        )
    if noise:
        import random

        rnd = random.Random(seed)
        points, facets = mesh.Topology
        moved = [
            (p.x + rnd.gauss(0, noise), p.y + rnd.gauss(0, noise), p.z + rnd.gauss(0, noise))
            for p in points
        ]
        mesh = Mesh.Mesh([[moved[i] for i in f] for f in facets])
    folder = tempfile.mkdtemp(prefix="fission180-fit-")
    path = os.path.join(folder, "part.stl")
    mesh.write(path)
    return Mesh.Mesh(path)


def _kinds(shape):
    out = {}
    for f in shape.Faces:
        k = f.Surface.TypeId.replace("Part::Geom", "").lower()
        out[k] = out.get(k, 0) + 1
    return out


def _radii(shape, kind):
    out = []
    for f in shape.Faces:
        s = f.Surface
        if s.TypeId == "Part::Geom" + kind:
            out.append(round(s.Radius if kind != "Toroid" else s.MinorRadius, 6))
    return sorted(out)


def _solid_ok(what, solid, part, rel=1e-3):
    if solid is None or solid.isNull() or len(solid.Solids) != 1:
        _bad("%s: no single solid" % what)
        return False
    if not solid.isValid():
        _bad("%s: not a valid solid" % what)
    if not all(sh.isClosed() for sh in solid.Shells):
        _bad("%s: not closed" % what)
    if abs(solid.Volume - part.Volume) > rel * part.Volume:
        _bad("%s: volume %.4f, the part's %.4f" % (what, solid.Volume, part.Volume))
    return True


def _convert(mesh, method="Prismatic", **kw):
    from fission180 import insert, mesh_fit

    began = work_clock.start()
    solid = insert.solid_from_mesh(mesh, method, **kw)
    took = work_clock.since(began)
    return solid, took, dict(mesh_fit.STATE.get("last") or {})


# -- the cases ---------------------------------------------------------------------------------
@case
def plate_holes_are_cylinders():
    part = plate()
    mesh = _stl(part)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("plate", solid, part, 1e-4):
        return
    kinds = _kinds(solid)
    if kinds != {"plane": 18, "cylinder": 12}:
        _bad("plate: faces %s, want 18 planes and 12 cylinders (%s)" % (kinds, stats.get("why")))
    radii = _radii(solid, "Cylinder")
    if any(abs(r - 1.5) > 1e-3 for r in radii):
        _bad("plate: hole radii %s, want 1.5" % radii)
    top = [
        f for f in solid.Faces if f.Surface.TypeId == "Part::GeomPlane" and abs(f.CenterOfMass.z - 5) < 1e-6
    ]  # fmt: skip
    if len(top) != 1 or len(top[0].Wires) != 13:
        _bad("plate: the top is not one face with 12 round holes")
    else:
        rims = [e for w in top[0].Wires[1:] for e in w.Edges]
        kinds = {e.Curve.TypeId for e in rims}
        off = [abs(e.Curve.Radius - 1.5) for e in rims if e.Curve.TypeId == "Part::GeomCircle"]
        if kinds != {"Part::GeomCircle"} or max(off) > 1e-3:
            _bad("plate: the holes' rims are not exact circles: %s" % sorted(kinds))
    _say("plate %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def turned_part_cones_and_torus():
    part = turned()
    mesh = _stl(part)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("turned", solid, part, 1e-4):
        return
    kinds = _kinds(solid)
    want = {"plane": 3, "cylinder": 3, "cone": 2, "toroid": 1}
    if kinds != want:
        _bad("turned: faces %s, want %s (%s)" % (kinds, want, stats.get("why")))
    radii = _radii(solid, "Cylinder")
    if len(radii) != 3 or any(abs(a - b) > 1e-3 for a, b in zip(radii, [2.0, 6.0, 10.0])):
        _bad("turned: cylinder radii %s, want 2, 6, 10" % radii)
    tori = [f.Surface for f in solid.Faces if f.Surface.TypeId == "Part::GeomToroid"]
    if tori and (abs(tori[0].MajorRadius - 7.5) > 1e-3 or abs(tori[0].MinorRadius - 1.5) > 1e-3):
        _bad("turned: fillet torus %.4f / %.4f, want 7.5 / 1.5" % (tori[0].MajorRadius, tori[0].MinorRadius))
    angles = sorted(
        round(math.degrees(f.Surface.SemiAngle), 3) for f in solid.Faces if f.Surface.TypeId == "Part::GeomCone"
    )  # fmt: skip
    want_angles = sorted([45.0, round(math.degrees(math.atan(3.0 / 5.0)), 3)])
    if len(angles) != 2 or any(abs(abs(a) - b) > 0.01 for a, b in zip(sorted(map(abs, angles)), want_angles)):
        _bad("turned: cone angles %s, want %s" % (angles, want_angles))
    _say("turned %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def bracket_fillets_and_holes():
    part = bracket()
    mesh = _stl(part)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("bracket", solid, part, 1e-4):
        return
    kinds = _kinds(solid)
    if kinds != {"plane": 8, "cylinder": 6}:
        _bad("bracket: faces %s, want 8 planes and 6 cylinders (%s)" % (kinds, stats.get("why")))
    radii = _radii(solid, "Cylinder")
    want = [3.0, 3.0, 4.0, 4.0, 4.0, 5.0]
    if len(radii) != 6 or any(abs(a - b) > 1e-3 for a, b in zip(radii, want)):
        _bad("bracket: cylinder radii %s, want %s" % (radii, want))
    lines = [e for e in solid.Edges if e.Curve.TypeId == "Part::GeomLine"]
    tangent = [e for e in lines if abs(e.Length - 40.0) < 1e-3 and abs(e.BoundBox.XMin - 11.0) < 1e-3]
    if len(tangent) != 1:
        _bad("bracket: the inside fillet does not meet the base along its exact tangent line")
    _say("bracket %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def domes_are_spheres():
    part = domes()
    mesh = _stl(part, 0.05, 0.5)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("domes", solid, part, 1e-4):
        return
    kinds = _kinds(solid)
    if kinds != {"plane": 6, "sphere": 12}:
        _bad("domes: faces %s, want 6 planes and 12 spheres (%s)" % (kinds, stats.get("why")))
    radii = _radii(solid, "Sphere")
    if any(abs(r - 1.5) > 1e-3 for r in radii):
        _bad("domes: sphere radii %s" % radii)
    _say("domes %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def domes_standing_askew():
    """The same plate turned in space: each dome's rim crosses the ball's own seam."""
    import FreeCAD as App

    part = domes()
    part.Placement = App.Placement(App.Vector(70, -25, 40), App.Rotation(20, 35, -15))
    solid, took, stats = _convert(_stl(part, 0.05, 0.5))
    if not _solid_ok("askew domes", solid, part, 1e-4):
        return
    if _kinds(solid) != {"plane": 6, "sphere": 12}:
        _bad("askew domes: faces %s, want 6 planes and 12 spheres (%s)" % (_kinds(solid), stats.get("why")))
    _say("askew domes -> %d faces in %.2f s" % (len(solid.Faces), took))


@case
def a_noisy_scan():
    part = plate()
    mesh = _stl(part, max_length=1.0, noise=0.01)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("scan", solid, part, 1e-3):
        return
    kinds = _kinds(solid)
    if kinds.get("cylinder") != 12 or len(solid.Faces) > 40:
        _bad("scan: faces %s, want 12 cylinders and the plate's flat faces (%s)" % (kinds, stats.get("why")))
    radii = _radii(solid, "Cylinder")
    if any(abs(r - 1.5) > 0.01 for r in radii):
        _bad("scan: hole radii %s, want 1.5 within 0.01" % radii)
    if took > 60:
        _bad("scan: %d triangles took %.1f s" % (mesh.CountFacets, took))
    _say("scan %d triangles -> %d faces in %.2f s (tolerance %.4f)" % (mesh.CountFacets, len(solid.Faces), took, stats.get("tolerance", 0)))


@case
def a_noisy_turned_scan():
    """Small triangles (0.6 mm) moved by noise (0.01 mm) beside a small fillet: once the
    whole part fell back to flat faces (an edge across a round face's seam, a corner moved
    far off where two surfaces meet almost tangent), or a cone was lost. Two draws of the
    noise; in each the big cylinders and both cones stay."""
    part = turned()
    for seed in (7, 6):
        mesh = _stl(part, max_length=0.6, noise=0.01, seed=seed)
        solid, took, stats = _convert(mesh)
        what = "turned scan %d" % seed
        if not _solid_ok(what, solid, part, 1e-3):
            continue
        big = [f for f in solid.Faces if f.Area > 5.0]
        radii = [f.Surface.Radius for f in big if f.Surface.TypeId == "Part::GeomCylinder"]
        cones = [f for f in big if f.Surface.TypeId == "Part::GeomCone"]
        # (a strip of the small fillet may also be fitted as a short cylinder: within tolerance)
        missing = [r for r in (2.0, 6.0, 10.0) if not any(abs(r - x) <= 0.01 for x in radii)]
        if missing or len(cones) != 2:
            _bad(
                "%s: big cylinders %s and %d cones, want radii 2, 6, 10 among them and 2 cones (%s)"
                % (what, sorted(round(x, 3) for x in radii), len(cones), stats.get("why"))
            )
        _say("%s: %d triangles -> %d faces in %.2f s" % (what, mesh.CountFacets, len(solid.Faces), took))


def knob():
    """A knob 36 across and 14 high, its top edge rounded by 3, twelve flutes, a hole of 6."""
    import FreeCAD as App
    import Part

    V = App.Vector
    shape = Part.makeCylinder(18, 14)
    shape = shape.makeFillet(3, [e for e in shape.Edges if e.CenterOfMass.z > 13])
    for k in range(12):
        a = math.pi * k / 6.0
        shape = shape.cut(Part.makeCylinder(3, 30, V(20 * math.cos(a), 20 * math.sin(a), -5)))
    return shape.cut(Part.makeCylinder(3, 10, V(0, 0, -1)))


@case
def a_knobs_flat_top_is_not_its_round():
    """The flat top has corners only on the rim, where the round touches it: it was taken for
    part of the round, and the 3,000 triangles there came out as faces of their own. A flute
    with the surface's seam across it came out inside out."""
    part = knob()
    mesh = _stl(part, linear=0.05, angular=0.3)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("knob", solid, part, 1e-3):
        return
    kinds = _kinds(solid)
    if kinds.get("toroid") != 1 or kinds.get("cylinder", 0) < 24 or len(solid.Faces) > 60:
        _bad("knob: faces %s, want 1 round, 12 flutes, 12 lands, the hole (%s)" % (kinds, stats.get("why")))
    flutes = [r for r in _radii(solid, "Cylinder") if abs(r - 3.0) < 5e-3]
    if len(flutes) != 13:
        _bad("knob: %d cylinders of radius 3, want 12 flutes and the hole" % len(flutes))
    _say("knob %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def a_noisy_bracket_scan():
    """Triangles of 1.2 mm moved by noise of 0.05 mm: the faces a few hundredths of a degree
    off square, the fillet's border anywhere near its true line, triangles folded over at the
    holes' rims. All 17,500 triangles came out as faces of their own."""
    part = bracket()
    mesh = _stl(part, max_length=1.2, noise=0.05, seed=3)
    solid, took, stats = _convert(mesh)
    if not _solid_ok("bracket scan", solid, part, 3e-3):
        return
    kinds = _kinds(solid)
    if kinds != {"plane": 8, "cylinder": 6}:
        _bad("bracket scan: faces %s, want 8 planes, 6 cylinders (%s)" % (kinds, stats.get("why")))
    radii = _radii(solid, "Cylinder")
    for got, want in zip(radii, [3.0, 3.0, 4.0, 4.0, 4.0, 5.0]):
        if abs(got - want) > 0.35:
            _bad("bracket scan: cylinder radii %s" % radii)
            break
    _say("bracket scan %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def a_fine_scan_with_rounded_edges():
    """Triangles of 0.5 mm with 0.05 mm of noise (each tilted by 10 degrees), 2 mm holes, edges
    rounded by 1 mm: cleaned, its big faces and holes found, the small rounds left sharp and
    said. (Before: refused, or minutes and then triangles.)"""
    from fission180 import insert

    from . import scan_samples

    mesh = scan_samples.bracket_scan(patch=False)
    solid, took, stats = _convert(mesh)
    sharp = scan_samples.scan_bracket(rounded=False)  # the part as it should come out
    if not _solid_ok("fine scan", solid, sharp, 3e-3):
        return
    if _kinds(solid) != _kinds(sharp):
        _bad("fine scan: faces %s, want %s (%s)" % (_kinds(solid), _kinds(sharp), stats.get("why")))
    for got, want in zip(_radii(solid, "Cylinder"), [1.0, 1.0, 3.5, 4.0, 6.0, 6.0]):
        if abs(got - want) > (0.02 if want < 2 else 0.1):
            _bad("fine scan: cylinder radii %s" % _radii(solid, "Cylinder"))
            break
    rounded = stats.get("rounded") or {}
    if abs((rounded.get("radius") or 0.0) - 1.0) > 0.4:
        # (known to about a triangle: these are 0.5 mm; on 0.35 mm ones it says 1.06)
        _bad("fine scan: rounded edges of %s mm, want 1" % rounded.get("radius"))
    if "put them back with Fillet" not in insert.convert_note():
        _bad("fine scan: the rounds left out are not said: %r" % insert.convert_note())
    _say("fine scan %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def a_very_noisy_scan_is_right_or_refused():
    """The same with 0.15 mm of noise (each triangle tilted by about 25 degrees): once a solid
    without the 7 mm hole came out, 3 mm off the scan, and nothing said so."""
    from . import scan_samples

    solid, took, stats = _convert(scan_samples.bracket_scan(patch=False, noise=0.15))
    sharp = scan_samples.scan_bracket(rounded=False)
    if not _solid_ok("very noisy scan", solid, sharp, 6e-3):
        return
    if _kinds(solid) != _kinds(sharp):
        _bad("very noisy scan: faces %s, want %s (%s)" % (_kinds(solid), _kinds(sharp), stats.get("why")))
    for got, want in zip(_radii(solid, "Cylinder"), [1.0, 1.0, 3.5, 4.0, 6.0, 6.0]):
        if abs(got - want) > (0.05 if want < 2 else 0.5):
            _bad("very noisy scan: cylinder radii %s" % _radii(solid, "Cylinder"))
            break
    if abs(stats.get("noise", 0.0) - 0.15) > 0.03:
        _bad("very noisy scan: noise of %s mm, want 0.15" % stats.get("noise"))
    _say("very noisy scan -> %d faces in %.2f s" % (len(solid.Faces), took))


@case
def one_bad_region_goes_back_alone():
    """A region whose face cannot be made (here the bore's, made to fail) becomes triangles
    alone: the other round faces stay fitted and the solid is still one valid solid (before:
    the whole part fell back to flat faces)."""
    from fission180 import mesh_fit

    part = turned()
    mesh = _stl(part)
    kept = mesh_fit._face

    def failing(f, wires, areas):
        m = f["model"]
        if m.kind == "cylinder" and abs(m.radius - 2.0) < 0.01:
            raise ValueError("made to fail")
        return kept(f, wires, areas)

    mesh_fit._face = failing
    try:
        solid, _took, stats = _convert(mesh)
    finally:
        mesh_fit._face = kept
    if not _solid_ok("one bad region", solid, part, 1e-3):
        return
    kinds = _kinds(solid)
    if kinds.get("cylinder") != 2 or kinds.get("cone") != 2 or kinds.get("toroid") != 1:
        _bad("one bad region: the other round faces were not kept: %s" % kinds)
    if stats.get("demoted") != 1:
        _bad("one bad region: %s regions left as triangles, want 1" % stats.get("demoted"))
    if kinds.get("plane", 0) < 20:
        _bad("one bad region: the bore is not triangles: %s" % kinds)


@case
def organic_free_form_top():
    """Organic: the hill becomes one smooth B-spline face; the flat faces and the hole stay
    planes and a cylinder: the part's own 7 faces."""
    part = bump()
    mesh = _stl(part)
    solid, took, stats = _convert(mesh, method="Organic")
    if not _solid_ok("organic bump", solid, part, 1e-3):
        return
    kinds = _kinds(solid)
    if kinds != {"plane": 5, "cylinder": 1, "bsplinesurface": 1}:
        _bad("organic bump: faces %s, want 5 planes, the hole and one smooth top (%s)" % (kinds, stats.get("why")))
    _say("organic bump %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))
    flat, _took, _stats = _convert(mesh)  # Prismatic: the hill stays triangles
    if any(f.Surface.TypeId == "Part::GeomBSplineSurface" for f in flat.Faces):
        _bad("prismatic bump: a B-spline face (that is Organic's)")


@case
def organic_scan_of_an_ellipsoid():
    """Organic on a closed free-form scan: smooth patches cover it, one valid solid."""
    part = ellipsoid()
    mesh = _stl(part, max_length=0.8)
    solid, took, stats = _convert(mesh, method="Organic")
    if not _solid_ok("organic ellipsoid", solid, part, 2e-3):
        return
    kinds = _kinds(solid)
    if kinds.get("bsplinesurface", 0) < 10 or len(solid.Faces) > 400:
        _bad("organic ellipsoid: faces %s (%s)" % (kinds, stats.get("why")))
    _say("organic ellipsoid %d triangles -> %d faces in %.2f s" % (mesh.CountFacets, len(solid.Faces), took))


@case
def cancel_stops_the_whole_conversion():
    """Cancel (asked for each time how far it is) leaves nothing converted, said in words; it
    built one flat face per triangle all the same before, as long again on a big mesh."""
    from fission180 import insert, mesh_fit

    mesh = _stl(plate())
    # stopped at once, while fitting, and while the flat faces are made
    for last in (0.0, 0.3, 0.95):
        calls = []

        def go_on(fraction):
            calls.append(fraction)
            return fraction < last

        mesh_fit.PROGRESS = go_on
        try:
            _convert(mesh, "Faceted" if last > 0.9 else "Prismatic")
            _bad("cancel at %s: something was converted" % last)
        except insert.ConvertStopped as exc:
            if "Stopped" not in str(exc):
                _bad("cancel at %s: %s" % (last, exc))
        finally:
            mesh_fit.PROGRESS = None
        if not calls or not mesh_fit.STATE.get("cancelled"):
            _bad("cancel at %s: not asked, or not said (%s)" % (last, calls[:3]))
    solid, _took, _stats = _convert(mesh)  # (and the next one runs as ever)
    if solid is None or not solid.isValid():
        _bad("cancel: the next conversion failed")


def sculpted(drilled=False, size=50):
    """A lumpy ball (size 50: 5,000 triangles), 60 across, flat or round nowhere."""
    import FreeCAD as App
    import Mesh
    import MeshPart
    import Part

    ball = Mesh.createSphere(30.0, size)
    points, facets = ball.Topology
    moved = []
    for p in points:
        a = math.atan2(p.y, p.x)
        grow = 1.0 + 0.12 * math.sin(3 * a) * (1 - (p.z / 30.0) ** 2) + 0.08 * math.sin(p.z / 6.0)
        moved.append((p.x * grow, 0.8 * p.y * grow, 1.1 * p.z))
    mesh = Mesh.Mesh([[moved[i] for i in f] for f in facets])
    if drilled:
        drill = Part.makeCylinder(6, 100, App.Vector(3, 0, -50))
        tool = MeshPart.meshFromShape(Shape=drill, LinearDeflection=0.05, AngularDeflection=0.3)
        from fission180 import mesh as mesh_steps

        found = mesh_steps.combine_meshes(mesh, [tool], "Cut")
        mesh = found[0] if isinstance(found, tuple) else found
    return mesh


@case
def a_free_form_body_is_seen_at_once():
    """Looking for planes and cylinders in a sculpted body took minutes (16,000 triangles:
    300 s, now 9) and found nothing; a hole drilled through one is still a true cylinder."""
    from fission180 import insert

    mesh = sculpted()
    solid, took, stats = _convert(mesh)
    if len(solid.Faces) != mesh.CountFacets or not stats.get("free_form", 0) > 0.95:
        _bad("free form: %d faces, %s" % (len(solid.Faces), stats))
    if "Organic" not in insert.convert_note():
        _bad("free form: Organic is not offered")
    _say("free form %d triangles in %.2f s" % (mesh.CountFacets, took))
    mesh = sculpted(True)
    solid, took, stats = _convert(mesh)
    if _radii(solid, "Cylinder") != [6.0] and not any(
        abs(r - 6.0) < 0.02 for r in _radii(solid, "Cylinder")
    ):
        _bad("free form with a hole: cylinders %s (%s)" % (_radii(solid, "Cylinder"), stats))
    _say("free form with a hole %d triangles in %.2f s" % (mesh.CountFacets, took))


@case
def flat_reading_for_a_rebuild():
    part = plate()
    mesh = _stl(part)
    solid, _took, _stats = _convert(mesh, fit=False)
    if solid is None or any(f.Surface.TypeId != "Part::GeomPlane" for f in solid.Faces):
        _bad("fit=False: round faces made")


@case
def the_timeline_step_fits():
    import FreeCAD as App

    from fission180 import insert

    part = turned()
    mesh = _stl(part)
    doc = App.newDocument("Fission180MeshFit")
    try:
        obj = doc.addObject("Mesh::Feature", "Turned")
        obj.Mesh = mesh
        body, step = insert.convert_mesh(obj, "Prismatic", True)
        doc.recompute()
        shape = step.Shape
        if shape.isNull() or not shape.Solids:
            _bad("feature: no solid (%s)" % list(step.State))
            return
        kinds = _kinds(shape)
        if kinds.get("toroid") != 1 or kinds.get("cone") != 2:
            _bad("feature: faces %s" % kinds)
        if not step.FitRound:
            _bad("feature: a new Convert Mesh step does not fit round areas")
        # a design converted before the fitting (no FitRound saved: restored as off) keeps its
        # flat faces, so the steps after it find the faces they were made on
        step.FitRound = False
        step.touch()
        doc.recompute()
        if any(f.Surface.TypeId != "Part::GeomPlane" for f in step.Shape.Faces):
            _bad("feature: an older design's step made round faces")
        step.FitRound = True
        step.Method = "Faceted"
        doc.recompute()
        if any(f.Surface.TypeId != "Part::GeomPlane" for f in step.Shape.Faces):
            _bad("feature: Faceted made round faces")
    finally:
        App.closeDocument(doc.Name)


def main():
    done = 0
    for fn in CASES:
        try:
            fn()
            done += 1
        except Exception as exc:
            import traceback

            _bad("%s: %s\n%s" % (fn.__name__, exc, traceback.format_exc()))
    _say("done %d" % done)
