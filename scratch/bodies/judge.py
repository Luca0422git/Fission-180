# the chosen bodies with the checks as they are now, the program's own loop. BODIES=cut,cut2,...
import os,sys,time,pickle,gzip,traceback,re,numpy as np,Part,FreeCAD as App
from fission180 import generative as gen, shape_study_check as ssc, shape_study_core as score
from Fission180Tests.headless import generative_real_check as g
from fission180 import shape_study_creases as cr
exec(open(os.environ["JUDGE_AT"]+"/unseen.py").read())
class Told(cr.Skin):
    def __init__(self,shape,original,mesh,limits=None,cube=0.0):
        super().__init__(shape,original,mesh,limits,cube); self.kept=None
        if os.environ.get("KEEP"): self.kept=dict(shape=shape.exportBrepToString(),original=original.exportBrepToString(),limits=limits.exportBrepToString() if limits is not None else None,cube=cube,nodes={k:tuple(v) for k,v in mesh.Nodes.items()},vol=[mesh.getElementNodes(e) for e in mesh.Volumes],calls=[])
    def highest_steps(self,stress,used,*m):
        out=yield from super().highest_steps(stress,used,*m); part=[c for c in self.creases if getattr(c,"lost",False)]
        print("@@    creases %d, judged only in part %d, unjudged %s"%(len(self.creases),len(part),self.unjudged),flush=True)
        for c in self.creases if now[0]=="form" else []:
            try:
                if np.linalg.norm(c.along(4).mean(0)[:2]-[25,-5])<.5:
                    mean,at,edge=self.mean(c,np.asarray(stress)); times=self._open(c)[1]
                    print("@@    the corner at 25, -5: turn %.1f, mean %.4g MPa x %.3g = %.4g MPa at %s, elements %.3g, in part %s"%(c.turn,mean,times,mean*times,np.round(at,2).tolist(),edge,c.lost),flush=True)
            except Exception: print("@@    corner:",traceback.format_exc()[-300:],flush=True)
        now[1]+=1
        try:
            if self.kept: self.kept["calls"].append((stress,used,m)); pickle.dump(self.kept,open(os.environ["JUDGE_AT"]+"/%s-%d.pkl"%(now[0],now[1]),"wb"))
            told(self,stress,used,"%s look %d"%tuple(now))
        except Exception: print("@@    unseen:",traceback.format_exc()[-400:],flush=True)
        return out
cr.Skin=Told
D=os.environ["JUDGE_AT"]+"/"; import resource
FILES={"cut":"again-cut","cut2":"again-cut2","mill2":"again-mill2","free2":"again-free2","gravity":"again-gravity","print":"crease-print-solid","pair":"crease-pair-solid","bracket":"again-bracket","free4":"free4-43g","mill3":"crease-mill3-shape4","free5":"free5-40g","free6":"free5-46g","free6b":"free6-43g","form":"free6-43g"}
COARSE=dict(gen.core.DETAILS); now=[None,0]
for name in os.environ["BODIES"].split(","):
    try:
        now[:]=[name,0]; gen.core.DETAILS["draft"]=g.COARSE if name!="bracket" else COARSE["draft"]
        doc=App.openDocument(D+FILES[name]+".FCStd"); study=gen.studies(doc)[0]; rows=gen.rows(study)
        r=rows[0] if rows else {"name":"","material":None}
        if name=="bracket":
            shape=Part.Shape(); shape.importBrepFromString(gzip.open(D+"again-bracket-body1.brep.gz","rt").read()); shape=shape.Solids[0]
        elif name=="form":
            shape=Part.Shape(); shape.importBrepFromString(gzip.open(D+"free6-43g-form.brep.gz","rt").read()); shape=shape.Solids[0]
        else: shape=gen.solid_of(doc.getObject(r["name"]))
        found=gen.materials(study); mat=next((x for x in found if x["name"]==r["material"]),found[0])
        step=float(r.get("cube") or gen.core.step_for(gen.Space(study).box,gen.settings(study)))
        setup=gen.ENGINE["setup"](study,gen.kept(study),mat,step)
        goal=r.get("goal") or gen.settings(study).get("light") or {}; wanted,move=gen.core.asked_of(goal); print("@@",name,"goal",goal,flush=True); wanted=1.1 if name=="bracket" else wanted
        setup.asked=wanted
        answers,failed=[],None
        while not answers or len(answers)<int(os.environ.get("FORCE","0")) or score.once_more(answers,wanted,move):
            t=time.time(); size=score.FINER*(answers[-1]["element"] or answers[-1]["usual"]) if answers else 0.0
            try: answers.append(ssc.check_part(shape,setup,size,timeout=2400,like=answers[-1] if answers else None))
            except Exception as e: failed=str(e) or type(e).__name__; print("@@ %s mesh %d no answer: %s"%(name,len(answers)+1,failed),flush=True); break
            a=answers[-1]; print("@@ %s mesh %d: %s nodes %.0f s, most memory so far %.1f GB solver %.1f GB FreeCAD, counted %.4g surely %.4g at %s, sharp %s own %s cut %s"%(name,len(answers),a["nodes"],time.time()-t,resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/1e6,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6,a["safety"],a["surely"],a["at"],*[a.get(k) and (round(a[k]["safety"],3),a[k]["at"]) for k in ("sharp","own","cut")]),flush=True)
            for q in a["cases"]: print("@@    %s SF %.4g / %.4g, %.4g MPa at %s, %s, elements %.3g, open %r rough %s long %s least %s"%(q["label"],q["safety"],q["surely"],q["stress"],q["at"],q["where"],q["edge"],q["open"],q.get("rough"),q.get("long"),q.get("least")),flush=True)
        out=score.together(answers,wanted,move,failed); said=score.verdict(out,wanted,move)
        print("@@ VERDICT %s (%g asked): %s %s | %s"%(name,wanted,score.tone({"state":said[0],"text":said[1],"new":out,"wanted":wanted}),said[0],said[1]),flush=True)
        App.closeDocument(doc.Name)
    except Exception: print("@@ FAILED",name,traceback.format_exc().replace("\n"," / ")[-900:],flush=True)
print("@@ done",flush=True); sys.stdout.flush(); os._exit(0)
