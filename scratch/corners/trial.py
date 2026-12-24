# TRIAL=<body>:<variant>: the body made anew from its cubes, its inside corners, and whether it still gives a form
import os,sys,time,pickle,collections,traceback,numpy as np,Part
from fission180 import voxel_body_core as core,voxel_solid as vs,voxel_core
HERE=os.environ["CORNERS_AT"]; sys.path.insert(0,HERE); from cr_ import edges; n,v=os.environ["TRIAL"].split(":")
core.FILLET,vs.INTO={"old":(0.0,.5),"fill":(1.0,.5),"flat":(1.0,.15)}[v]
def rd(f): s=Part.Shape(); s.importBrep(f); return s
try:
    F=HERE+"/set/%s/"%n; z=np.load(F+"in.npz"); t=time.time(); r={"rule":pickle.load(open(F+"rule.pkl","rb"))} if os.path.exists(F+"rule.pkl") else {}
    shape=rd(F+"shape.brep").Solids[0]; keep=[rd(F+f) for f in sorted(os.listdir(F)) if f.startswith("keep")]
    m=vs.solid(voxel_core.Grid(z["origin"],float(z["step"]),z["density"].shape),z["density"],shape,keep=keep,volume=float(z["volume"]) or None,known=z["known"].astype(bool),**r); s=m.shape; h=float(z["step"])
    s.exportBrep(HERE+"/%s-%s.brep"%(n,v)); x=m.facts
    sp=[np.array(a) for a in vs.mesh_of(shape,h)]; kp=[[np.array(a) for a in vs.mesh_of(k,h)] for k in keep if k.Solids]; C=np.array([tuple(q.CenterOfMass) for q in s.Faces])
    ds=np.abs(core._signed(C,*sp)); dk=np.min([np.abs(core._signed(C,*k)) for k in kp]+[np.full(len(C),9.)],0); kind=np.where(dk<1e-3,"kept",np.where(ds<1e-3,"limit","skin")); L=collections.Counter()
    for a,i,j,e,_m in edges(s):
        l=e.Length
        if a is not None and a>30: L["-".join(sorted((kind[i],kind[j]))),30 if a<=40 else 40 if a<=55 else 55 if a<=70 else 70]+=l
    print("@@ MADE %s %s: %.0f mm3 (%.0f asked), %d faces, worst element %s, tries %s, needles '%s', valid %s, %.0f s; mm of inside corners at 30-40/40-55/55-70/70+:"%(n,v,s.Volume,m.work.asked,len(s.Faces),x["quality"],x["tries"],x["needles"],s.isValid(),time.time()-t),"  ".join("%s %s"%(k,"/".join("%.0f"%L[k,g] for g in (30,40,55,70))) for k in sorted({q for q,_ in L})),x["notes"],flush=True)
    try:
        t=time.time(); f=vs.form(m); f=getattr(f,"shape",f); f=f[0] if isinstance(f,tuple) else f; print("@@ FORM %s %s: %s, %.0f s"%(n,v,"%.0f mm3 %d faces"%(f.Volume,len(f.Faces)) if hasattr(f,"Volume") else f,time.time()-t),flush=True)
    except Exception as e: print("@@ FORM %s %s refused: %s"%(n,v,e),flush=True)
except Exception: print("@@ FAILED",n,v,traceback.format_exc().replace("\n"," / ")[-900:],flush=True)
sys.stdout.flush(); os._exit(0)
