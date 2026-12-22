# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes fixtures/exchange/ezdxf_layers.dxf, its binary twin, lib3mf_inch.3mf, trimesh_two.3mf and
occt_*.step / .igs with other programs' libraries (`pip install ezdxf lib3mf trimesh cadquery-ocp`;
not needed to run the tests):

    python make_dxf_fixtures.py exchange

ezdxf_layers.dxf, in inches: one case to a layer, with the box the layer's curves fill (worked out by
hand in SIZES of dxf_read_cases.py). The .3mf in inches is a 1 x 2 x 3 in block twice, 10 in to each
side of (0, 5, 0). The STEP and IGES files are one box, (10, 0, 0) to (60.8, 25.4, 12.7) mm."""

import os
import sys

import ezdxf

OUT = sys.argv[1]
MIRRORED = {"extrusion": (0, 0, -1)}


def dxf():
    doc = ezdxf.new("R2000")
    doc.header["$INSUNITS"] = 1
    m = doc.modelspace()

    def on(layer, **more):
        if layer not in doc.layers:
            doc.layers.add(layer)
        return dict(more, layer=layer)

    m.add_line((1, 2), (5, 9), dxfattribs=on("line"))
    m.add_circle((10, 5), 3, dxfattribs=on("circle mirrored", **MIRRORED))
    m.add_arc((10, 5), 3, 0, 90, dxfattribs=on("arc mirrored", **MIRRORED))
    path = [(10, 5, 0, 0, 0), (20, 5, 0, 0, 1), (20, 9, 0, 0, 0)]
    m.add_lwpolyline(path, dxfattribs=on("polyline mirrored", **MIRRORED))
    m.add_polyline2d([(10, 5), (20, 5), (20, 9)], close=True, dxfattribs=on("old polyline"))
    m.add_ellipse((10, 5), (6, 0), 0.5, dxfattribs=on("ellipse"))
    m.add_open_spline([(0, 0), (1, 3), (3, 3), (4, 0)], dxfattribs=on("spline"))
    block = doc.blocks.new("PART", base_point=(1, 1))
    block.add_line((1, 1), (5, 1), dxfattribs={"layer": "0"})
    block.add_circle((3, 6), 1, dxfattribs={"layer": "0"})
    m.add_blockref("PART", (10, 20), dxfattribs=on("block"))
    m.add_blockref("PART", (10, 20), dxfattribs=on("block mirrored", **MIRRORED))
    m.add_blockref("PART", (10, 20), dxfattribs=on("block scaled", xscale=-2, yscale=3))
    m.add_blockref("PART", (0, 0), dxfattribs=on("block turned", rotation=90))
    star = doc.blocks.new("*U7")
    star.add_line((0, 0), (4, 3), dxfattribs={"layer": "0"})
    m.add_blockref("*U7", (10, 20), dxfattribs=on("block without a name"))
    more = dict(column_count=3, row_count=2, column_spacing=10, row_spacing=7)
    m.add_blockref("*U7", (10, 20), dxfattribs=on("block array", **more))
    outer = doc.blocks.new("OUTER")
    outer.add_blockref("PART", (1, 1), dxfattribs={"layer": "0"})
    outer.add_circle((0, 0), 1, dxfattribs={"layer": "circle of the block"})
    m.add_blockref("OUTER", (10, 20), dxfattribs=on("block in a block"))
    m.add_text("words", dxfattribs=on("text"))
    m.add_point((0, 0), dxfattribs=on("text"))
    m.add_hatch().paths.add_polyline_path([(0, 0), (1, 0), (1, 1)])
    doc.saveas(os.path.join(OUT, "ezdxf_layers.dxf"))
    doc.saveas(os.path.join(OUT, "ezdxf_layers_binary.dxf"), fmt="bin")


def meshes():
    import lib3mf
    import trimesh

    w = lib3mf.get_wrapper()
    model = w.CreateModel()
    model.SetUnit(lib3mf.ModelUnit.Inch)
    mesh = model.AddMeshObject()
    box = trimesh.creation.box((1, 2, 3))
    points, triangles = [], []
    for corner in box.vertices:
        points.append(lib3mf.Position())
        for i in range(3):
            points[-1].Coordinates[i] = float(corner[i])
    for face in box.faces:
        triangles.append(lib3mf.Triangle())
        for i in range(3):
            triangles[-1].Indices[i] = int(face[i])
    mesh.SetGeometry(points, triangles)
    both = model.AddComponentsObject()
    both.AddComponent(mesh, w.GetTranslationTransform(10, 0, 0))
    both.AddComponent(mesh, w.GetTranslationTransform(-10, 0, 0))
    model.AddBuildItem(both, w.GetTranslationTransform(0, 5, 0))
    model.QueryWriter("3mf").WriteToFile(os.path.join(OUT, "lib3mf_inch.3mf"))
    box = trimesh.creation.box((20, 30, 40))
    box.apply_translation((50, 0, 0))
    scene = trimesh.Scene([box, trimesh.creation.box((10, 10, 10))])
    scene.export(os.path.join(OUT, "trimesh_two.3mf"))


def solids():
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.gp import gp_Pnt
    from OCP.IGESControl import IGESControl_Writer
    from OCP.Interface import Interface_Static
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    box = BRepPrimAPI_MakeBox(gp_Pnt(10, 0, 0), gp_Pnt(60.8, 25.4, 12.7)).Shape()
    writer = STEPControl_Writer()
    for unit in ("INCH", "CM"):
        Interface_Static.SetCVal_s("write.step.unit", unit)
        writer = STEPControl_Writer()
        writer.Transfer(box, STEPControl_AsIs)
        writer.Write(os.path.join(OUT, "occt_%s.step" % unit.lower()))
    for unit in ("INCH", "M"):
        writer = IGESControl_Writer(unit, 1)
        writer.AddShape(box)
        writer.ComputeModel()
        writer.Write(os.path.join(OUT, "occt_%s.igs" % unit.lower()))


dxf()
meshes()
solids()
