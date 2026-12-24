"""Which nodes stood under a crease that never looked at them, before 24 December 2026, 16:20 UTC: told(skin, stress, used, name) prints how many, the highest
stress among them beside the one that decides, and whether they would decide. Alone, on what judge.py kept (KEEP=1: <body>-<mesh>.pkl):
  KEPT=<file.pkl>[,<file.pkl>] freecadcmd -c "exec(open('scratch/bodies/unseen.py').read())" """
import os,sys,pickle,time,numpy as np
from fission180 import shape_study_creases as cr
BASE=cr.Skin
def told(sk,stress,used,name="",down=0.33):
    t=time.time(); stress=np.asarray(stress); values=np.where(used,stress,-np.inf); rows=cr.finish(BASE.highest_steps(sk,stress,used)); top=rows[0]["low"]
    mine=[c for c in sk.creases if sk._is_skin(c) or sk._joint(c)]+sk._beside_round(); peak={id(c):sk._peak(c,values) for c in mine}; bent=sk._beside_round(); out=[]; looked=0
    for n in np.argsort(-values):
        if values[n]<down*top: break
        looked+=1; p=sk.points[n]; here=sk._at(p)
        if any(not any(sk._free(f) for f in c.faces) for c in here): here=[]
        by=[c for c in here if sk._is_skin(c) or sk._joint(c)]+[c for c in bent if sk._zone(c,p[None])[0]]
        if by and values[n]>max(peak.get(id(c),0.0) for c in by): out.append((round(float(values[n]),2),np.round(p,2).tolist()))
    print("@@ %s: of %d nodes above %.0f %% of the deciding %.4g MPa, %d stood under a crease that never looked at them; the highest %s; %s (%.0f s)"%(name,looked,100*down,top,len(out),out[:3],"THEY WOULD DECIDE" if out and out[0][0]>=top else "they decide nothing: the verdict stays" if out else "none",time.time()-t),flush=True)
class Mesh:
    def __init__(self,k): self.Nodes=k["nodes"]; self.v=k["vol"]; self.Volumes=range(len(self.v))
    def getElementNodes(self,e): return self.v[e]
if os.environ.get("KEPT"):
    import Part
    def br(t):
        q=Part.Shape(); q.importBrepFromString(t); return q
    for f in os.environ["KEPT"].split(","):
        k=pickle.load(open(f,"rb")); sk=cr.Skin(br(k["shape"]),br(k["original"]),Mesh(k),br(k["limits"]) if k["limits"] else None,k["cube"])
        for stress,used,_m in k["calls"]: told(sk,stress,used,f)
    sys.stdout.flush(); os._exit(0)
