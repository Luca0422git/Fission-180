# SPDX-License-Identifier: LGPL-2.1-or-later
"""Makes fixtures/exchange/blender_parts.* (written by Blender 5.3) and pixar_assembly.usdz (by
Pixar's USD library): files of other programs for test_fbx_core and test_usd_core. Needs
`pip install bpy usd-core` (not needed to run the tests):

    python make_exchange_fixtures.py exchange

blender_parts: Plate, a 20 x 30 x 40 mm box at (100, 0, 0) turned 90 degrees about Z (85 .. 115,
-10 .. 10, -20 .. 20; 24000 mm3), and Peg, a 10 mm cube 50 mm along X in a frame 500 mm up that
mirrors X (-55 .. -45; 1000 mm3).
pixar_assembly, in inches, Z up: World/A (a reference) and World/B (a payload) are bolt.usdc in the
package (a 2 in cube and a 1 in cube under it: 9 in3 each), at x 10 and at y 10; V a variant whose
chosen "big" is a 3 in cube (27 in3); a hidden mesh and a Sphere that do not come in."""

import bpy,math,sys,os
F=sys.argv[1]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=1,location=(0.1,0,0)); o=bpy.context.object; o.scale=(0.02,0.03,0.04); o.rotation_euler=(0,0,math.pi/2); o.name='Plate'
bpy.ops.object.empty_add(location=(0,0,0.5)); e=bpy.context.object; e.scale=(-1,1,1); e.name='Mirror'
bpy.ops.mesh.primitive_cube_add(size=0.01,location=(0.05,0,0)); c=bpy.context.object; c.parent=e; c.name='Peg'
bpy.ops.export_scene.fbx(filepath=F+'/blender_parts.fbx')
bpy.ops.wm.usd_export(filepath=F+'/blender_parts.usdc')
bpy.ops.wm.usd_export(filepath=F+'/blender_parts.usda',convert_orientation=True)
from pxr import Usd,UsdGeom,Gf,UsdUtils
import tempfile
D=tempfile.mkdtemp()
cube=[(0,0,0),(1,0,0),(1,1,0),(0,1,0),(0,0,1),(1,0,1),(1,1,1),(0,1,1)]; q=[(0,3,2,1),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7),(4,5,6,7)]
def mesh(st,path,s):
    m=UsdGeom.Mesh.Define(st,path); m.CreatePointsAttr([Gf.Vec3f(*(s*v for v in c)) for c in cube]); m.CreateFaceVertexCountsAttr([4]*6); m.CreateFaceVertexIndicesAttr([i for f in q for i in f]); return m
st=Usd.Stage.CreateNew(D+'/bolt.usdc'); r=UsdGeom.Xform.Define(st,'/Bolt'); mesh(st,'/Bolt/Head',2); mesh(st,'/Bolt/Tip',1).AddTranslateOp().Set((0,0,-1)); st.SetDefaultPrim(r.GetPrim()); st.Save()
st=Usd.Stage.CreateNew(D+'/assembly.usdc'); UsdGeom.SetStageMetersPerUnit(st,0.0254); UsdGeom.SetStageUpAxis(st,'Z')
UsdGeom.Xform.Define(st,'/World')
a=UsdGeom.Xform.Define(st,'/World/A'); a.GetPrim().GetReferences().AddReference('./bolt.usdc'); a.AddTranslateOp().Set((10,0,0))
b=UsdGeom.Xform.Define(st,'/World/B'); b.GetPrim().GetPayloads().AddPayload('./bolt.usdc','/Bolt'); b.AddTranslateOp().Set((0,10,0))
mesh(st,'/World/Hidden',5).CreateVisibilityAttr('invisible'); UsdGeom.Sphere.Define(st,'/World/Ball')
v=UsdGeom.Xform.Define(st,'/World/V').GetPrim(); vs=v.GetVariantSets().AddVariantSet('size')
for n,s in(('small',.5),('big',3)):
    vs.AddVariant(n); vs.SetVariantSelection(n)
    with vs.GetVariantEditContext(): mesh(st,'/World/V/Part',s)
st.Save(); UsdUtils.CreateNewUsdzPackage(D+'/assembly.usdc',F+'/pixar_assembly.usdz')
