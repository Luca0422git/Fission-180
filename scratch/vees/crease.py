# V<half>:vee:<R>:<phase>: a notch of two flat faces, its ends <half> degrees to both sides on a circle of R, the corner <phase> degrees beside the
# lowest place; V<half>:arc:<R>:0 the round notch through the same ends; V<half>:arc@<r>:<R>:0 the round one of the same middle with radius r
# the stress at an inside corner made of flat facets, against the true arc's. SET_=<arc|step angle>:<R>:<phase 0 crease at 45, .5 facet at 45>;...
import os, sys, time, math, json, pickle
import numpy as np, Part
import FreeCAD as App
from Fission180Tests.headless import shape_study_check as t
from Fission180Tests.headless.shape_study_check import new_doc, one_face, at, make_body
from fission180 import shape_study_check as c, simulation as sim, material, bodies
T,LEG,W=10.0,30.0,10.0; C=os.environ["CREASE_OUT"].rstrip("/")+"/"; os.makedirs(C,exist_ok=True)
def around(step,phase):
    return [a for a in (step*(k+phase) for k in range(-9,10)) if -179.9<a<179.9]
def corner(step,phase,half):
    """angles (deg from the middle of the arc) of the arc points used as vertices"""
    if isinstance(step,tuple):  # (facets of two sizes in turn; phase: which crease is at the highest place)
        a,b=step; up=[0.0]; down=[0.0]
        for k in range(40): up.append(up[-1]+(a,b)[k%2]); down.append(down[-1]-(b,a)[k%2])
        return [-half]+[x for x in sorted(set(up+down)) if -half+4<x<half-4]+[half]
    return [-half]+[a for a in (step*(k+phase) for k in range(-90,91)) if -half+0.25*step<a<half-0.25*step]+[half]
def angle(kind):
    return tuple(float(x) for x in kind.split("+")) if "+" in kind else float(kind)
def shape(form,kind,R,phase):
    """L: two legs, void centre (T+R,T+R), the arc's middle looks to the corner. N: a strip 6R+20 x 2T+... with a half-round notch from above"""
    if form[0]=="V": half=float(form[1:]); cx,cy=30.0+R,T+R; base=270.0
    elif form=="L":
        cx=cy=T+R; base=225.0; half=45.0
    else:
        cx,cy=30.0+R,T+R; base=270.0; half=90.0
    P=lambda a: App.Vector(cx+R*math.cos(math.radians(base+a)),cy+R*math.sin(math.radians(base+a)),0)
    if form=="O":  # a strip with a hole, 10 mm above and below it
        H=2*(T+R); box=Part.makeBox(2*cx,H,W); an=[] if kind.startswith("arc") else around(angle(kind),phase)
        w=Part.Wire(Part.Circle(App.Vector(cx,cy,0),App.Vector(0,0,1),float(kind[4:] or R)).toShape()) if not an else Part.makePolygon([P(a) for a in an]+[P(an[0])])
        return box.cut(Part.Face(w).extrude(App.Vector(0,0,W))),an,cx,cy,base
    if form=="L": pts=[P(half),App.Vector(T+R+LEG,T,0),App.Vector(T+R+LEG,0,0),App.Vector(0,0,0),App.Vector(0,T+R+LEG,0),App.Vector(T,T+R+LEG,0),P(-half)]
    elif form[0]=="V":
        top=P(half).y; r0=float(kind[4:]) if kind.startswith("arc@") else R; open_=math.degrees(math.acos((cy-top)/r0))
        Q=lambda a: App.Vector(cx+r0*math.cos(math.radians(base+a)),cy+r0*math.sin(math.radians(base+a)),0)
        pts=[Q(open_),App.Vector(2*cx,top,0),App.Vector(2*cx,0,0),App.Vector(0,0,0),App.Vector(0,top,0),Q(-open_)]
    else: pts=[P(half),App.Vector(2*cx,cy,0),App.Vector(2*cx,0,0),App.Vector(0,0,0),App.Vector(0,cy,0),P(-half)]
    edges=[Part.makeLine(a,b) for a,b in zip(pts,pts[1:])]
    if form[0]=="V" and kind.startswith("arc"): edges.append(Part.Arc(Q(-open_),Q(0),Q(open_)).toShape()); an=[]
    elif kind=="arc": edges.append(Part.Arc(P(-half),P(0),P(half)).toShape()); an=[]
    else:
        an=[-half,phase,half] if form[0]=="V" else corner(angle(kind),phase,half); v=[P(a) for a in an]; edges+=[Part.makeLine(a,b) for a,b in zip(v,v[1:])]
    return Part.Face(Part.Wire(edges)).extrude(App.Vector(0,0,W)),an,cx,cy,base
def run(form,kind,R,phase):
    s,an,cx,cy,base=shape(form,kind,R,phase); name="Crease"; doc=new_doc(name); body=make_body(doc,s,"L"); material.assign(body,"steel")
    study=sim.create_study(doc,"static_stress",None,[body])
    real=R; R0=float(kind[4:]) if kind.startswith("arc@") else R; L=R*math.radians(float(form[1:])-phase if form[0]=="V" else np.mean(angle(kind))) if an else R*math.radians(25); cases=[]
    for n,(f,label) in enumerate((((140,-140,0),"bending"),) if form=="L" else (((2000,0,0),"pulled"),((0,-300,0),"bending"))):
        case=sim.load_cases(study)[0]["id"] if not n else sim.add_load_case(study,label); cases.append(case)
        sim.add_item(study,"constraint","fixed",[(body,one_face(body,at("y",T+R+LEG) if form=="L" else at("x",0.0)))],None,None,case)
        m=math.sqrt(sum(x*x for x in f)); sim.add_item(study,"load","force",[(body,one_face(body,at("x",T+R+LEG if form=="L" else 2*cx)))],{"magnitude":m,"direction":"vector","vector":[x/m for x in f]},None,case)
    bodies.add_prop(study,"App::PropertyString",c.SPOTS_PROP,"Fission180"); bodies.add_prop(study,"App::PropertyBool",c.SMOOTH_PROP,"Fission180"); setattr(study,c.SMOOTH_PROP,True)
    G=T/3.0; sizes=[1.3,0.53,0.23,0.095] if an else ([1.0,0.4,0.2] if form[0]=="V" else [1.3,0.6,0.3])
    Rr=R/5.0; sizes=[h*Rr for h in sizes]  # (facets of 25 degrees at R 5: as in the body, 2.2 mm)
    if an and form[0]!="V": sizes=sorted(set(sizes+[L/20.0]),reverse=True)
    if os.environ.get("FIRST"): sizes=sizes[:int(os.environ["FIRST"])]
    places=None
    for h in sizes:
        P=lambda a,z:[cx+R0*math.cos(math.radians(base+a)),cy+R0*math.sin(math.radians(base+a)),z]
        if places is None: spots=[P(a,z)+[2.2*h,h] for a in ((phase,phase-10,phase+10) if form[0]=="V" and an else (-40,-20,0,20,40)) for z in (0,W/2)]
        else: spots=[list(p)+[4*h if h>.05 else 3*h,h] for p in places]
        setattr(study,c.SPOTS_PROP,json.dumps([[float(x) for x in q] for q in spots])); sim.set_settings(study,{"mesh":{"size_mm":G,"max_turn":30.0,"min_pct":max(1.0,min(20.0,50*h/G))}})
        a0=time.time(); job=sim.Job(study); state=job.wait(600)
        if job.state!="done": print("@@ FAILED",kind,R,phase,h,job.message,flush=True); continue
        rows={}; places=[]
        for case,label in zip(cases,("bending",) if form=="L" else ("pulled","bending")):
            r=sim.results(study,case); p=np.array([tuple(q) if q is not None else (np.nan,)*3 for q in r.points],float); v=np.array([np.nan if x is None else x for x in r.values("von_mises")],float)
            ok=np.isfinite(p).all(1)&np.isfinite(v); p,v=p[ok],v[ok]
            near=(np.hypot(p[:,0]-cx,p[:,1]-cy)<2.2*R)&((form!="O")|(p[:,1]<cy+.05*R)); p,v=p[near],v[near]
            rows[label]=(p.astype(np.float32),v.astype(np.float32)); said=[]
            for zone,which in (("mid",abs(p[:,2]-W/2)<W/4),("end",(p[:,2]<W/8)|(p[:,2]>W*7/8))):
                i=np.flatnonzero(which)[np.argmax(v[which])]; q=p[i]; places.append([float(x) for x in q])
                said.append("%s %.4g at %.1f deg z %.2f"%(zone,v[i],(math.degrees(math.atan2(q[1]-cy,q[0]-cx))%360-base),q[2]))
            print("@@ %s %s R%g ph%g h %.3f (h/L %.3f) %s: %s | %d nodes %.0f s"%(form,kind,R,phase,h,h/L,label,", ".join(said),r.mesh.NodeCount,time.time()-a0),flush=True)
        pickle.dump({"form":form,"kind":kind,"c":(cx,cy,base),"R":R,"phase":phase,"h":h,"L":L,"angles":an,"rows":rows,"spots":spots},open(C+"%s_%s_R%g_p%g_h%.4f.pkl"%(form,kind,R,phase,h),"wb"))
    App.closeDocument(doc.Name)
for w in os.environ["SET_"].split(";"):
    fo,k,R,ph=w.split(":")
    try: run(fo,k,float(R),float(ph))
    except Exception:
        import traceback; traceback.print_exc()
print("@@ done",flush=True); sys.stdout.flush(); os._exit(0)
