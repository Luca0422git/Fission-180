# SPDX-License-Identifier: LGPL-2.1-or-later
"""Convert Mesh, Prismatic, fits the round faces (known issue "Convert Mesh (Prismatic) merges
flat faces only"); only real input.

Fixtures written at the start (FreeCAD makes the parts, MeshPart exports them as STL files):
  turned.stl  a turned part: a shaft (radius 10) with a 45-degree chamfer, a step (radius 6)
              with a round fillet (1.5) in its corner, a cone to the tip, a bore (radius 2)
  plate.stl   a plate 80 x 60 x 5 with a 10 x 8 grid of 3 mm holes, meshed finely (over
              8,000 triangles: the conversion shows its progress window)

A  INSERT > Insert Mesh with turned.stl, OK: a mesh body.
B  MESH > Convert Mesh, click the mesh body: a solid of 9 faces: 3 flat, 3 cylinders of
   radius 2, 6 and 10, 2 cones, 1 torus (the fillet); its volume is the part's, not the
   mesh's (the triangles cut across the round faces).
C  Method Faceted: one flat face per triangle; Prismatic again: the 9 faces.
D  OK: the mesh body hidden, the new body active, "Convert Mesh 1" in the timeline.
E  Ctrl+Z: the body gone; Ctrl+Y: back with its 9 faces.
F  INSERT > Insert Mesh with plate.stl, OK; MESH > Convert Mesh, click it: the progress window
   was opened and is closed again; 80 cylinders of radius 1.5 and 86 flat faces; OK.
"""

import math
import os
import tempfile

from Fission180Tests.gui import bodies_steps as s
from Fission180Tests.gui import blend_steps as b
from Fission180Tests.gui import harness as h
from Fission180Tests.gui import insert_steps as i

state = {}


def _part_turned():
    from Fission180Tests.headless import mesh_fit_check

    return mesh_fit_check.turned()


def _kinds(shape):
    out = {}
    for f in shape.Faces:
        k = f.Surface.TypeId.replace("Part::Geom", "").lower()
        out[k] = out.get(k, 0) + 1
    return out


def mesh(label):
    for m in i.mesh_bodies():
        if m.Label == label:
            return m
    return None


def body():
    found = s.bodies()
    return found[-1] if found else None


# -- fixtures ----------------------------------------------------------------------------------
def write_fixtures():
    import MeshPart

    from Fission180Tests.headless import mesh_tools

    folder = tempfile.mkdtemp(prefix="fission180-round-")
    part = _part_turned()
    state["turned_volume"] = part.Volume
    mesh_t = MeshPart.meshFromShape(Shape=part, LinearDeflection=0.02, AngularDeflection=0.3)
    state["turned"] = os.path.join(folder, "turned.stl")
    mesh_t.write(state["turned"])
    state["plate"] = os.path.join(folder, "plate.stl")
    state["plate_n"] = mesh_tools.write_stl(state["plate"], "holes", (0.005, 0.25))
    h.check("the plate is over 8,000 triangles", state["plate_n"] > 8000, state["plate_n"])


# -- A ----------------------------------------------------------------------------------------
def a_insert():
    i.use_file(state["turned"])
    h.fit()
    h.ribbon("Insert Mesh")


def a_ok():
    h.task_button("OK")


def a_check():
    h.check("a mesh body 'turned'", mesh("turned") is not None, [m.Label for m in i.mesh_bodies()])
    h.check("dialog closed", i.panel() is None)


# -- B ----------------------------------------------------------------------------------------
def b_convert():
    i.ribbon_tab("MESH")
    h.fit()
    h.ribbon("Convert Mesh")


def b_click():
    h.click(i.mesh_click_point(mesh("turned")))


def b_check():
    found = body()
    h.check("a solid body", found is not None, s.bodies())
    if found is None:
        return
    shape = found.Shape
    kinds = _kinds(shape)
    h.check(
        "9 faces: 3 flat, 3 cylinders, 2 cones, 1 torus",
        kinds == {"plane": 3, "cylinder": 3, "cone": 2, "toroid": 1},
        kinds,
    )
    radii = sorted(round(f.Surface.Radius, 3) for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder")
    h.check("cylinders of radius 2, 6 and 10", radii == [2.0, 6.0, 10.0], radii)
    tori = [f.Surface for f in shape.Faces if f.Surface.TypeId == "Part::GeomToroid"]
    h.check(
        "the fillet is a torus of radius 1.5",
        len(tori) == 1 and abs(tori[0].MinorRadius - 1.5) < 1e-3,
        [t.MinorRadius for t in tori],
    )
    h.check(
        "the part's volume (the true round faces)",
        i.within(shape.Volume, state["turned_volume"], 1e-4),
        (shape.Volume, state["turned_volume"]),
    )
    h.check("a valid solid", shape.isValid() and len(shape.Solids) == 1)
    s.no_popups("Convert Mesh")


# -- C ----------------------------------------------------------------------------------------
def c_faceted():
    p = i.panel()
    if p is not None:
        b.choose(p.method, "Faceted")


def c_check_faceted():
    found = body()
    faces = found.Shape.Faces if found is not None else []
    h.check(
        "faceted: flat faces only, one per triangle",
        len(faces) > 1000 and all(f.Surface.TypeId == "Part::GeomPlane" for f in faces),
        len(faces),
    )


def c_prismatic():
    p = i.panel()
    if p is not None:
        b.choose(p.method, "Prismatic")


def c_check_prismatic():
    found = body()
    h.check("prismatic again: 9 faces", found is not None and len(found.Shape.Faces) == 9)


# -- D ----------------------------------------------------------------------------------------
def d_ok():
    h.task_button("OK")


def d_check():
    h.check("dialog closed", i.panel() is None)
    found = body()
    h.check("the body stays with 9 faces", found is not None and len(found.Shape.Faces) == 9)
    m = mesh("turned")
    h.check("mesh body hidden", m is not None and not s.shown(m))
    h.check("the new body is active", found is not None and h.body() is found)
    if found is not None:
        h.check(
            "timeline: Convert Mesh 1",
            i.timeline_kind_title(found.Tip) == "Convert Mesh 1",
            i.timeline_kind_title(found.Tip),
        )


# -- E ----------------------------------------------------------------------------------------
def e_undo():
    i.undo()


def e_check_undo():
    h.check("Ctrl+Z: body gone", len(s.bodies()) == 0, len(s.bodies()))


def e_redo():
    i.redo()


def e_check_redo():
    found = body()
    h.check("Ctrl+Y: back with 9 faces", found is not None and len(found.Shape.Faces) == 9)


# -- F ----------------------------------------------------------------------------------------
def f_insert():
    from fission180 import mesh_fit

    state["windows"] = mesh_fit.STATE["windows"]
    i.use_file(state["plate"])
    h.ribbon("Insert Mesh")


def f_ok():
    h.task_button("OK")


def f_convert():
    h.fit()
    h.ribbon("Convert Mesh")


def f_click():
    h.click(i.mesh_click_point(mesh("plate")))


def f_check():
    from fission180 import mesh_fit

    h.check(
        "the progress window was opened",
        mesh_fit.STATE["windows"] > state["windows"],
        (mesh_fit.STATE["windows"], state["windows"]),
    )
    h.check("... and is closed again", mesh_fit.STATE.get("window") is None)
    found = body()
    shape = found.Shape if found is not None else None
    kinds = _kinds(shape) if shape is not None else {}
    h.check("80 round holes and 86 flat faces", kinds == {"plane": 86, "cylinder": 80}, kinds)
    if shape is not None:
        radii = {round(f.Surface.Radius, 3) for f in shape.Faces if f.Surface.TypeId == "Part::GeomCylinder"}
        h.check("every hole of radius 1.5", radii == {1.5}, radii)
        holes = 80 * 60 * 5 - 80 * math.pi * 1.5**2 * 2
        h.check("the part's volume", i.within(shape.Volume, holes, 1e-4), shape.Volume)
    s.no_popups("Convert Mesh of a big mesh")


def f_finish():
    h.task_button("OK")
    i.no_file()
    h.shot("end")


h.run(
    "convert_mesh_round",
    [
        i.new_design("ConvertMeshRound"),
        write_fixtures,
        a_insert,
        a_ok,
        a_check,
        b_convert,
        b_click,
        b_check,
        c_faceted,
        c_check_faceted,
        c_prismatic,
        c_check_prismatic,
        d_ok,
        d_check,
        e_undo,
        e_check_undo,
        e_redo,
        e_check_redo,
        f_insert,
        f_ok,
        f_convert,
        f_click,
        f_check,
        f_finish,
    ],
    paced_by="state",
)
