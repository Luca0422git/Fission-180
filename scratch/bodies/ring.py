# an arm with a boss and a bolt hole (ring faces, a sharp corner at the boss's foot): as it is, then as a Shape Optimization study
import os,sys,traceback,Part,FreeCAD as App
from Fission180Tests.headless import shape_study_check as T
from fission180 import material, simulation as sim, shape_setup, shape_study, shape_study_check as ck, shape_study_core as score
V=App.Vector
try:
    T.switch_on(); doc=T.new_doc("Ring")
    arm=Part.makeBox(100,40,12,V(0,-20,0)).fuse(Part.makeCylinder(14,22,V(80,0,0))).removeSplitter().cut(Part.makeCylinder(6,22,V(80,0,0)))
    body=T.make_body(doc,arm.Solids[0],"Arm"); material.assign(body,"steel")
    study=sim.create_study(doc,"shape_optimization",None,[body])
    sim.add_item(study,"constraint","fixed",[(body,T.one_face(body,T.at("x",0.0)))])
    sim.add_item(study,"load","force",[(body,T.one_face(body,lambda f:"Cylinder" in f.Surface.TypeId and abs(f.Surface.Radius-6)<1e-6))],{"magnitude":float(os.environ.get("FORCE_N","1200")),"direction":"vector","vector":[0,0,-1]})
    setup=shape_setup.setup_of(study); a=ck.check_part(setup.shape,setup)
    print("@@ the arm as it is: counted %.4g surely %.4g at %s %s; the person's corner %s"%(a["safety"],a["surely"],a["at"],a["cases"][0]["where"],a["own"]),flush=True)
    for percent in (50.0,35.0):
        shape_study.set_criteria(study,{"percent":percent}); shape_study.set_criteria(study,{"detail":"coarse"}) if "detail" in shape_study.criteria(study) else None
        done=T.solve(study); new=done.get("new") or {}
        print("@@ %g %%: %s | %s | own %s sharp %s cut %s | nodes %s"%(percent,score.tone(done) if done else "",done.get("text"),new.get("own"),new.get("sharp"),new.get("cut"),new.get("nodes")),flush=True)
        for n in T.sim_notes(study): print("@@    note:",n,flush=True)
except Exception: print("@@ FAILED",traceback.format_exc()[-1500:],flush=True)
print("@@ END",flush=True); sys.stdout.flush(); os._exit(0)
