# splinters in the corners of a faceted round notch, and facets against a cylinder: the check's number on three meshes, and the round truth
import os,sys,math,time,traceback,numpy as np,Part,FreeCAD as App
from Fission180Tests.headless import shape_study_check as t
from fission180 import shape_setup,shape_study_check as ck,shape_study_core as score,simulation as sim,material
V=App.Vector
def three(name,shape,setup,cube,n=3):
    setup.cube=cube; a=None; out=[]
    for k in range(n):
        t0=time.time(); a=ck.check_part(shape,setup,(score.FINER*(a["element"] or a["usual"])) if a else 0.0,like=a)
        c=a["cases"][0]; mean=a["stress"]*a["safety"]/a["surely"]; out.append((mean,a["stress"]))
        print("@@ %-22s cube %.3g mesh %d: nodes %6d counted %.4g mean %.4g peak %.4g at %s elements %.3g rough %s | %s | %s %.0f s"%(name,cube,k+1,a["nodes"],a["stress"],mean,c.get("peak") or 0,c["at"],c.get("edge") or 0,a["rough"],a["open"],c["where"][:70],time.time()-t0),flush=True)
    return a
def notch():
    doc=t.new_doc("Splinter"); body,study=t.cantilever(doc,(60.,6.,15.),2000.,down=(1,0,0)); setup=shape_setup.setup_of(study); bar=body.Shape.copy()
    def arc(step0,R,d):
        step=25. if isinstance(step0,str) else step0; CUBE=2*R*math.sin(math.radians(step/2))
        turns=[-90.]+[a for a in (step*(n+.5) for n in range(-9,10)) if abs(a)<90-.25*step]+[90.]
        p=[np.array((R*math.sin(math.radians(a)),-R*math.cos(math.radians(a)))) for a in turns]; out=[p[0]]
        for a,b,c in zip(p,p[1:],p[2:]):
            if d<=0: out.append(b); continue
            w=min(np.linalg.norm(a-b),np.linalg.norm(c-b)); out+= [b+(a-b)/np.linalg.norm(a-b)*d*w*.35, b+(c-b)/np.linalg.norm(c-b)*d*w*.75]
        out.append(p[-1])
        if isinstance(step0,str):  # u<jitter mm>: facets of 0.14, 0.33 and 0.85 of a cube in turn, corners off the circle by the jitter
            j=float(step0[1:]); a=-90.; out=[p[0]]; k=0
            while True:
                a+=math.degrees(2*math.asin((.14,.33,.85)[k%3]*CUBE/2/R)); k+=1
                if a>84: break
                r=R+j*(1,-1)[k%2]; out.append(np.array((r*math.sin(math.radians(a)),-r*math.cos(math.radians(a)))))
            out.append(p[-1])
        pts=[V(30+x,-1,15+z) for x,z in [*out,(R,1.),(-R,1.)]]
        return bar.cut(Part.Face(Part.makePolygon(pts+pts[:1])).extrude(V(0,8,0))).Solids[0]
    for w in os.environ["NOTCH"].split(","):
        step,R,*ds=w.split(":"); step=step if step[0]=='u' else float(step); R=float(R); cube=2*R*math.sin(math.radians((25. if isinstance(step,str) else step)/2))
        if "t" in ds: three("round R%g"%R,bar.cut(Part.makeCylinder(R,8,V(30,-1,15),V(0,1,0))).Solids[0],setup,cube,2); ds.remove("t")
        for d in ds: three("facets %s, splinter %s"%(step,d),arc(step,R,float(d)),setup,cube)
def rod():
    doc=t.new_doc("Rod"); block=Part.makeBox(30,30,10,V(-15,-15,0)); bar=Part.makeCylinder(5,35); whole=block.fuse(bar).removeSplitter()
    body=t.make_body(doc,whole.Solids[0],"Rod"); material.assign(body,"steel"); study=sim.create_study(doc,"static_stress",None,[body])
    sim.add_item(study,"constraint","fixed",[(body,t.one_face(body,t.at("z",0.0)))])
    f=np.array(eval(os.environ.get("PUSH","(0,0,5000)")),float); m=np.linalg.norm(f)
    sim.add_item(study,"load","force",[(body,t.one_face(body,t.at("z",35.0)))],{"magnitude":float(m),"direction":"vector","vector":[float(x) for x in f/m]}); setup=shape_setup.setup_of(study)
    for w in os.environ["ROD"].split(","):
        A,B,n,*ds=w.split(":"); A,B,n=float(A),float(B),int(n)  # (A along the rod, B along the block: the void's middle at r=5+B, z=10+A)
        P=lambda a:(5+B-B*math.cos(math.radians(a)),10+A-A*math.sin(math.radians(a)))
        if "t" in ds:
            ds.remove("t")
            if A==B: e=Part.Arc(*(V(P(a)[0],0,P(a)[1]) for a in (0,45,90))).toShape()
            else: b=Part.BSplineCurve(); b.interpolate([V(P(a)[0],0,P(a)[1]) for a in range(0,91,5)],InitialTangent=V(0,0,-1),FinalTangent=V(1,0,0)); e=b.toShape()
            q=[V(P(90)[0],0,P(90)[1]),V(5+B,0,9),V(3,0,9),V(3,0,P(0)[1]),V(5,0,P(0)[1])]; q[4]=V(P(0)[0],0,P(0)[1])
            ring=Part.Face(Part.Wire([e]+[Part.makeLine(x,y) for x,y in zip(q,q[1:])])).revolve(V(),V(0,0,1),360); three("smooth %g x %g"%(A,B),whole.fuse(ring).removeSplitter().Solids[0],setup,2.2)
        N=16; pr=[P(90.*k/n) for k in range(n+1)]; (r0,z0),(r1,z1)=pr[0],pr[1]; pr[0]=(3.5,z0+(z0-z1)/(r1-r0)*1.5); (r0,z0),(r1,z1)=pr[-2],pr[-1]
        same=math.sqrt(math.pi/(N/2*math.sin(2*math.pi/N)))  # (the ring's area as the circle's)
        def cut(q): return [V(q[0]*same*math.cos(2*math.pi*(k+.5)/N),q[0]*same*math.sin(2*math.pi*(k+.5)/N),q[1]) for k in range(N)]
        rs=[cut(q) for q in pr]; fs=[Part.Face(Part.makePolygon(e+e[:1])) for e in (rs[0],rs[-1])]
        for a,b in zip(rs,rs[1:]): fs+=[Part.Face(Part.makePolygon([a[k-1],b[k-1],b[k],a[k],a[k-1]])) for k in range(N)]
        s=Part.makeSolid(Part.makeShell(fs)); s=s if s.Volume>0 else s.reversed(); solid=whole.fuse(s).removeSplitter()
        three("facets %g x %g / %d"%(A,B,n),solid.Solids[0],setup,2.2)
try:
    if os.environ.get("NOTCH"): notch()
    if os.environ.get("ROD"): rod()
except Exception: traceback.print_exc()
print("@@ END",flush=True); sys.stdout.flush(); os._exit(0)
