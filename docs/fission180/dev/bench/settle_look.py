"""Does the stress of a chosen body settle? Each chosen body of a saved generative design on ever finer meshes at the places that
decide (as settles() of Fission180Tests/headless/shape_study_check.py), the stress outside the held rims told apart, and the edges
at its place. Nothing of the program is changed. In FreeCAD 1.1.4, with Mod/Fission180 of the commit to test:

    LOOK_FILE=<design>.FCStd FISSION180_GENERATIVE=1 QT_QPA_PLATFORM=offscreen freecadcmd -c "exec(open('settle_look.py').read())"

LOOK_NAME: a name for the printed lines. LOOK_MORE: finer meshes after the first (3). LOOK_OUT: a .json for the numbers.
LOOK_TOOLS: a shape_study_check.py that has what_is_there(), when the commit's own has not (it came with d5bccbb82d7).
LOOK_COARSE=1: the design was made by generative_real_check (its coarser cubes for Draft).
LOOK_OUTCOME=1: only the outcome (or its form) of that number.
LOOK_FORM=1: the editable forms that were put into the design, not the outcomes' solids (their own outcome's setup).
LOOK_BREP=<file>.brep or .brep.gz: this body in place of the outcome's solid (a form saved on its own), held and loaded the same.
LOOK_NEAR=x,y,z,r: also the highest stress outside the rims within r mm of that place; the mesh gets finer there as well.
LOOK_SIZES=0,2.4,1.2: instead, a check of its own with elements of each of these sizes (mm; 0: the usual one) all over the body.
LOOK_HALF=1: instead, one check of its own with every element half as long, the rims' too, beside the usual one."""
import json, math, os, re, time, traceback
import FreeCAD as App
from fission180 import generative as gen, shape_study_check as ssc, shape_study_core as score


def look():
    path, get = os.environ["LOOK_FILE"], os.environ.get
    n, more, half = get("LOOK_NAME") or os.path.basename(path)[:-6], int(get("LOOK_MORE") or 3), get("LOOK_HALF")
    from Fission180Tests import headless
    tools = get("LOOK_TOOLS") or os.path.join(os.path.dirname(headless.__file__), "shape_study_check.py")
    box = {"math": math}
    exec(re.search(r"(?ms)^def what_is_there.*?(?=^def )", open(tools, encoding="utf-8").read())[0], box)
    there_ = box["what_is_there"]
    away, beside, measured0, out = {}, {}, ssc.measured, []
    near_ = [float(x) for x in (get("LOOK_NEAR") or "").split(",") if x]

    def measured(*a, **k):  # (only listens)
        rows = measured0(*a, **k)
        away.clear()
        if near_:
            import numpy as np
            sim, study_, held = ssc._sim(), a[0], a[1] if len(a) > 1 else k.get("held", ())
            for r in rows:
                got = sim.results(study_, r["id"])
                p = np.array([tuple(q) if q is not None else (np.nan,) * 3 for q in got.points], float)
                v = np.array([np.nan if x is None else x for x in got.values("von_mises")], float)
                ok = np.flatnonzero((np.linalg.norm(p - np.array(near_[:3]), axis=1) <= near_[3]) & np.isfinite(v))
                if len(ok) and held:
                    ok = ok[~ssc.near_rims(p[ok], held)[0]]
                if len(ok):
                    top = ok[np.argmax(v[ok])]; at = [float(x) for x in p[top]]
                    beside[str(r["id"])] = (float(v[top]), at, (ssc.edges_at(study_, [at]) if hasattr(ssc, "edges_at") else ssc.SizesOf(got.mesh).at([at]))[0], len(ok))
        away.update({str(r["id"]): (r["away"]["stress"], [float(x) for x in r["away"]["at"]], r["away"].get("edge")) for r in rows})
        return rows
    ssc.measured = measured
    if get("LOOK_COARSE"):
        from Fission180Tests.headless import generative_real_check as c
        gen.core.DETAILS["draft"] = c.COARSE
    doc = App.openDocument(path); study = gen.studies(doc)[0]
    rows = gen.rows(study)
    if not rows and get("LOOK_BREP"):  # (a study that was never worked out, and a body on its own)
        rows = [{"name": "", "title": "body", "mass": 0.0, "material": None, "safety": None, "number": 1}]
    for r in rows:
        if get("LOOK_OUTCOME") and str(r.get("number")) != get("LOOK_OUTCOME"):
            continue
        shape = gen.solid_of(doc.getObject(r["name"])) if r["name"] else None
        if get("LOOK_FORM"):
            from fission180 import bodies, form
            made = [b for b in doc.Objects if b.TypeId == "PartDesign::Body" and any(form.is_form(x) for x in b.Group)
                    and (not get("LOOK_OUTCOME") or re.match("Design from %s(?![0-9])" % re.escape(r["title"]), b.Label))]
            shape = bodies.global_shape(made[0]).copy() if len(made) == 1 else None
            print("LOOK %s: the form in the design: %s" % (n, "%d bodies with a form" % len(made) if shape is None else "%s, valid %s, %d solids, %d faces, %.2f mm3" % (
                made[0].Label, shape.isValid(), len(shape.Solids), len(shape.Faces), shape.Volume)), flush=True)
            shape = shape.Solids[0] if shape is not None and len(shape.Solids) == 1 else shape
        if get("LOOK_BREP"):
            import gzip, Part
            with (gzip.open if get("LOOK_BREP").endswith(".gz") else open)(get("LOOK_BREP"), "rt") as f:
                shape = Part.Shape(); shape.importBrepFromString(f.read())
            shape = shape.Solids[0]
        if shape is None:
            print("LOOK %s %s: no body" % (n, r["title"]), flush=True); continue
        found = gen.materials(study); mat = next((x for x in found if x["name"] == r["material"]), found[0])
        step = float(r.get("cube") or gen.core.step_for(gen.Space(study).box, gen.settings(study)))
        setup, res, size, part, before = gen.ENGINE["setup"](study, gen.kept(study), mat, step), None, 0.0, 1.0, None
        print("LOOK %s %s: %.2f g, safety in the run %.4g, %d faces, cube %.4g mm%s" % (
            n, r["title"], 1e3 * r["mass"], r["safety"] or 0, len(shape.Faces), step, ", EVERYTHING AT HALF SIZE" if half else ""), flush=True)
        def said():
            for i, (s, at, edge, count) in beside.items():
                print("LOOK   mesh %d, case %s, within %g mm of %s: %.5g MPa at %s, elements %.3g mm, %d nodes there" % (
                    k + 1, i, near_[3], near_[:3], s, [round(x, 4) for x in at], edge, count), flush=True)
                print("LOOK      %s: %s" % ([round(x, 4) for x in at], there_(shape, at)[:6]), flush=True)
        sizes = [float(x) for x in (get("LOOK_SIZES") or "").split(",") if x]
        for k in range(len(sizes) or (2 if half else more + 1)):
            size = sizes[k] if sizes else size
            begun = time.time()
            away.clear(); beside.clear()
            try:
                res = ssc.check_part(shape, setup, size, timeout=2400, like=None if half or sizes else res, part=part)
            except Exception as exc:
                print("LOOK   mesh %d: no answer after %.0f s: %s" % (k + 1, time.time() - begun, exc), flush=True)
                for c in (res or {}).get("cases") or ():  # (solved, but turned down: what it had measured all the same)
                    if str(c["id"]) in away:
                        s, at, edge = away[str(c["id"])]
                        print("LOOK   mesh %d, %s, turned down, but measured: OUTSIDE the rims %.5g MPa%s at %s, elements %.3g mm" % (
                            k + 1, c["label"], s, " (%+.1f %%)" % (100 * (s / before[str(c["id"])] - 1)) if (before or {}).get(str(c["id"])) else "",
                            [round(x, 4) for x in at], edge or 0), flush=True)
                        print("LOOK      %s: %s" % ([round(x, 4) for x in at], there_(shape, at)[:6]), flush=True)
                said()
                break
            size, part = ((0.5 * res["usual"], 0.5) if half else (score.FINER * (res["element"] or res["usual"]), 1.0))
            for c in res["cases"]:
                s, at, edge = away[str(c["id"])]; old = (before or {}).get(str(c["id"]))
                print("LOOK   mesh %d, %s: %s nodes, %.0f s, safety %.4g, counted %.5g MPa, %s; OUTSIDE the rims %.5g MPa%s at %s, elements %.3g mm" % (
                    k + 1, c["label"], res["nodes"], time.time() - begun, c["safety"] or 0, c["stress"], c.get("where", ""), s,
                    " (%+.1f %%)" % (100 * (s / old - 1)) if old else "", [round(x, 4) for x in at], edge or 0), flush=True)
                near = there_(shape, at)[:6]
                print("LOOK      %s: %s" % ([round(x, 4) for x in at], near), flush=True)
                out.append(dict(run=n, title=r["title"], half=bool(half), mesh=k + 1, case=c["label"], nodes=res["nodes"], safety=c["safety"],
                                counted=c["stress"], outside=s, at=at, edge=edge, there=near))
                if str(c["id"]) in beside:  # (made finer there too on the next mesh)
                    c.setdefault("places", []).append([beside[str(c["id"])][1], beside[str(c["id"])][2]])
            said()
            before = {i: a[0] for i, a in away.items()}
    if get("LOOK_OUT"):
        with open(get("LOOK_OUT"), "w") as f:
            json.dump(out, f, default=str)


try:
    look()
except BaseException:
    print("LOOK FAILED\n" + traceback.format_exc(), flush=True)
print("LOOK done", flush=True)
