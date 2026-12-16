// SPDX-License-Identifier: LGPL-2.1-or-later
// Fission 180 on the Quest: the same modelling steps FreeCAD uses (booleans, fillet, chamfer, shell, loft,
// B-spline fit, sweep, revolve, section, meshing), printed with all 17 digits. build.sh F180_QEMU_TEST=1 runs it
// on the Quest build (Android bionic under qemu-aarch64) and compares with occt_numbers.desktop, the output of
// the same file against the desktop OCCT (conda-forge occt 7.8.1 build 203, x86_64).
#include <BRepAlgoAPI_Cut.hxx>
#include <BRepAlgoAPI_Fuse.hxx>
#include <BRepAlgoAPI_Section.hxx>
#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepBuilderAPI_MakePolygon.hxx>
#include <BRepBuilderAPI_MakeWire.hxx>
#include <BRepFilletAPI_MakeChamfer.hxx>
#include <BRepFilletAPI_MakeFillet.hxx>
#include <BRepGProp.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepOffsetAPI_MakePipeShell.hxx>
#include <BRepOffsetAPI_MakeThickSolid.hxx>
#include <BRepOffsetAPI_ThruSections.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <BRepPrimAPI_MakeRevol.hxx>
#include <BRepPrimAPI_MakeSphere.hxx>
#include <BRepPrimAPI_MakeTorus.hxx>
#include <BRep_Tool.hxx>
#include <GC_MakeCircle.hxx>
#include <GProp_GProps.hxx>
#include <GeomAPI_PointsToBSpline.hxx>
#include <Geom_BSplineCurve.hxx>
#include <Poly_Triangulation.hxx>
#include <TColgp_Array1OfPnt.hxx>
#include <TopExp_Explorer.hxx>
#include <TopTools_ListOfShape.hxx>
#include <TopoDS.hxx>
#include <cmath>
#include <cstdio>

static void props(const char* name, const TopoDS_Shape& s)
{
    GProp_GProps v, a;
    BRepGProp::VolumeProperties(s, v);
    BRepGProp::SurfaceProperties(s, a);
    gp_Pnt c = v.CentreOfMass();
    std::printf("%-10s volume %.17g area %.17g centre %.17g %.17g %.17g\n", name, v.Mass(), a.Mass(), c.X(), c.Y(), c.Z());
}

int main()
{
    TopoDS_Shape box = BRepPrimAPI_MakeBox(10.0, 20.0, 30.0).Shape();
    TopoDS_Shape cyl = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(5, 10, 25), gp::DZ()), 3.7, 12.0).Shape();
    TopoDS_Shape fused = BRepAlgoAPI_Fuse(box, cyl).Shape();
    props("fuse", fused);
    TopoDS_Shape sph = BRepPrimAPI_MakeSphere(gp_Pnt(10, 20, 30), 6.3).Shape();
    TopoDS_Shape cut = BRepAlgoAPI_Cut(fused, sph).Shape();
    props("cut", cut);

    BRepFilletAPI_MakeFillet fil(box);
    for (TopExp_Explorer e(box, TopAbs_EDGE); e.More(); e.Next()) fil.Add(1.9, TopoDS::Edge(e.Current()));
    props("fillet", fil.Shape());
    BRepFilletAPI_MakeChamfer cha(box);
    for (TopExp_Explorer e(box, TopAbs_EDGE); e.More(); e.Next()) cha.Add(1.3, TopoDS::Edge(e.Current()));
    props("chamfer", cha.Shape());

    TopTools_ListOfShape faces;
    TopExp_Explorer fe(box, TopAbs_FACE);
    faces.Append(fe.Current());
    BRepOffsetAPI_MakeThickSolid thick;
    thick.MakeThickSolidByJoin(box, faces, -0.7, 1.e-6);
    props("shell", thick.Shape());

    BRepOffsetAPI_ThruSections loft(Standard_True, Standard_False);
    loft.AddWire(BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(GC_MakeCircle(gp_Ax2(gp::Origin(), gp::DZ()), 5.0).Value())).Wire());
    loft.AddWire(BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(GC_MakeCircle(gp_Ax2(gp_Pnt(1, 2, 15), gp_Dir(0.1, 0.2, 1)), 2.5).Value())).Wire());
    props("loft", loft.Shape());

    TColgp_Array1OfPnt pts(1, 7);
    for (int i = 1; i <= 7; ++i) pts(i) = gp_Pnt(3.0 * i, 4.0 * std::sin(0.7 * i), 2.0 * std::cos(0.4 * i));
    GeomAPI_PointsToBSpline fit(pts);
    Handle(Geom_BSplineCurve) spl = fit.Curve();
    double sum = 0;
    for (int i = 1; i <= spl->NbPoles(); ++i) sum += spl->Pole(i).X() + 2 * spl->Pole(i).Y() + 3 * spl->Pole(i).Z();
    std::printf("%-10s poles %d sum %.17g\n", "bspline", spl->NbPoles(), sum);
    TopoDS_Wire spine = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(spl)).Wire();
    gp_Pnt p0; gp_Vec d0; spl->D1(spl->FirstParameter(), p0, d0);
    TopoDS_Wire prof = BRepBuilderAPI_MakeWire(BRepBuilderAPI_MakeEdge(GC_MakeCircle(gp_Ax2(p0, gp_Dir(d0)), 0.8).Value())).Wire();
    BRepOffsetAPI_MakePipeShell pipe(spine);
    pipe.Add(prof);
    pipe.Build();
    pipe.MakeSolid();
    props("sweep", pipe.Shape());

    BRepBuilderAPI_MakePolygon poly;
    poly.Add(gp_Pnt(2, 0, 0)); poly.Add(gp_Pnt(5, 0, 0)); poly.Add(gp_Pnt(4, 0, 6)); poly.Add(gp_Pnt(2, 0, 4)); poly.Close();
    TopoDS_Shape rev = BRepPrimAPI_MakeRevol(poly.Wire(), gp_Ax1(gp::Origin(), gp::DZ()), 4.0).Shape();
    props("revolve", rev);

    TopoDS_Shape tor = BRepPrimAPI_MakeTorus(gp_Ax2(gp::Origin(), gp_Dir(0.3, 0, 1)), 10.0, 3.0).Shape();
    TopoDS_Shape c2 = BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(8, -20, 0), gp::DY()), 4.0, 40.0).Shape();
    BRepAlgoAPI_Section sec(tor, c2);
    GProp_GProps l;
    BRepGProp::LinearProperties(sec.Shape(), l);
    std::printf("%-10s length %.17g\n", "section", l.Mass());
    TopoDS_Shape tc = BRepAlgoAPI_Fuse(tor, c2).Shape();
    props("torus+cyl", tc);

    BRepMesh_IncrementalMesh mesh(cut, 0.05, Standard_False, 0.3);
    int tri = 0, nod = 0;
    double zsum = 0;
    for (TopExp_Explorer e(cut, TopAbs_FACE); e.More(); e.Next()) {
        TopLoc_Location loc;
        Handle(Poly_Triangulation) t = BRep_Tool::Triangulation(TopoDS::Face(e.Current()), loc);
        if (t.IsNull()) continue;
        tri += t->NbTriangles(); nod += t->NbNodes();
        for (int i = 1; i <= t->NbNodes(); ++i) zsum += t->Node(i).Z();
    }
    std::printf("%-10s triangles %d nodes %d zsum %.17g\n", "mesh", tri, nod, zsum);
    return 0;
}
