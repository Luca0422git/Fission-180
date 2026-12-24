# inside creases of finished solids: cr.py body:brep ...
import sys,numpy as np,Part,collections
import FreeCAD as App
def rd(f): s=Part.Shape(); s.importBrep(f); return s
def edges(s):
    '''[(angle: + inside, - outside, i, j, edge, middle)] for the edges between two faces; the way into a face is measured on the face'''
    F_=s.Faces; of=collections.defaultdict(list); out=[]
    for i,f in enumerate(F_):
        for e in f.Edges: of[e.hashCode()].append(i)
    byh={}
    for f in F_:
        for e in f.Edges: byh[e.hashCode()]=e
    for k,v in of.items():
        if len(v)!=2 or v[0]==v[1]: continue
        i,j=v; e=byh[k]; u=(e.FirstParameter+e.LastParameter)/2; m=e.valueAt(u); na,nb=[np.array(F_[q].normalAt(*F_[q].Surface.parameter(m))) for q in v]
        ang=np.degrees(np.arctan2(np.linalg.norm(np.cross(na,nb)),na@nb)); d=np.array(e.tangentAt(u)); w=np.cross(na,d); w/=max(np.linalg.norm(w),1e-12); st=min(1e-3,1e-2*e.Length)
        ins=[F_[i].isInside(App.Vector(*(np.array(m)+q*st*w)),1e-7,True) for q in (1,-1)]
        if ins[0]==ins[1]: out.append((None,i,j,e,m)); continue
        if ins[1]: w=-w
        out.append((ang if nb@w>0 else -ang,i,j,e,m))   # j's outward normal looks towards i's side: inside crease
    return out
def creases(n,brep,show=0):
    from fission180 import mesh_distance_core as md, voxel_solid as vs
    F='gset/bodies/%s/'%n; import os; z=np.load(F+'in.npz'); h=float(z['step'])
    s=rd(brep); s=s.Solids[0]; shells=[rd(F+'shape.brep')]+[rd(F+f) for f in sorted(os.listdir(F)) if f.startswith('keep')]
    tri=[]
    for q in shells: p,t=vs.mesh_of(q.Solids[0],h) if q.Solids else ((lambda a:(np.array([tuple(v) for v in a[0]]),np.array(a[1])))(q.tessellate(.01*h))); tri.append(np.asarray(p)[np.asarray(t)])
    near=md.Nearest(np.vstack(tri)) if hasattr(md,'Nearest') else None
    F_=s.Faces; mid=[]; nor=[]
    for f in F_:
        u=f.ParameterRange; c=f.CenterOfMass; a,b=f.Surface.parameter(c); mid.append(tuple(f.valueAt(a,b))); nor.append(tuple(f.normalAt(a,b)))
    mid=np.array(mid); nor=np.array(nor); flat=np.array([isinstance(f.Surface,Part.Plane) for f in F_])
    far=np.linalg.norm(near(mid,3*h)-mid,axis=1); free=flat&(far>1e-4*h)
    out=[]
    for ang,i,j,e,m in edges(s):
        if ang is None: out.append((0,'odd',e.Length,0,tuple(m))); continue
        kind='skin' if free[i] and free[j] else ('rim' if free[i] or free[j] else 'part')
        out.append((ang,kind,e.Length,min(F_[i].Area,F_[j].Area)**.5/h,tuple(round(x,1) for x in m)))
    return h,s,int(free.sum()),out
def table(n,brep):
    h,s,free,o=creases(n,brep); L='%-11s cube %.2f faces %4d free %4d'%(n,h,len(s.Faces),free)
    for kind in ('skin','rim'):
        a=np.array([x[0] for x in o if x[1]==kind]); L+=' | %s %d inside, over 10/15/20/25/40/45/60: %s, worst %.0f'%(kind,(a>0.5).sum(),' '.join(str((a>k).sum()) for k in (10,15,20,25,40,45,60)),a.max() if len(a) else 0)
    b=[x for x in o if x[1]=='skin']; 
    for lo,hi in ((0,.5),(.5,1),(1,1.5),(1.5,9)):
        a=[x[0] for x in b if x[0]>0.5 and lo<=x[2]/h<hi]; L+=' | edge %g-%g: %d, middle %.0f'%(lo,hi,len(a),np.median(a) if a else 0)
    print('@',L,flush=True)
if __name__=='__main__':
    b=Part.makeBox(10,10,10).cut(Part.makeBox(5,5,20)); print('@ test of the sign, one of 18 is +90:',sorted(round(x[0]) for x in edges(b)))
    for a in sys.argv[1:]: table(*a.split(':'))
