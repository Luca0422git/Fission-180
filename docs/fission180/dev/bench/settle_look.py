"""Does the stress of a chosen body settle? Each chosen body of a saved generative design on ever finer meshes at the places that
decide (as settles() of Fission180Tests/headless/shape_study_check.py), the stress outside the held rims told apart, and the edges
at its place. Nothing of the program is changed. In FreeCAD 1.1.4, with Mod/Fission180 of the commit to test:

    LOOK_FILE=<design>.FCStd FISSION180_GENERATIVE=1 QT_QPA_PLATFORM=offscreen freecadcmd -c "exec(open('settle_look.py').read())"

LOOK_NAME: a name for the printed lines. LOOK_MORE: finer meshes after the first (3). LOOK_OUT: a .json for the numbers.
LOOK_TOOLS: a shape_study_check.py that has what_is_there(), when the commit's own has not (it came with d5bccbb82d7).
LOOK_COARSE=1: the design was made by generative_real_check (its coarser cubes for Draft).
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
    away, measured0, out = {}, ssc.measured, []

    def measured(*a, **k):  # (only listens)
        rows = measured0(*a, **k)
        away.clear()
        away.update({str(r["id"]): (r["away"]["stress"], [float(x) for x in r["away"]["at"]], r["away"].get("edge")) for r in rows})
        return rows
    ssc.measured = measured
    if get("LOOK_COARSE"):
        from Fission180Tests.headless import generative_real_check as c
        gen.core.DETAILS["draft"] = c.COARSE
    doc = App.openDocument(path); study = gen.studies(doc)[0]
    for r in gen.rows(study):
        shape = gen.solid_of(doc.getObject(r["name"]))
        if shape is None:
            print("LOOK %s %s: no body" % (n, r["title"]), flush=True); continue
        found = gen.materials(study); mat = next((x for x in found if x["name"] == r["material"]), found[0])
        step = float(r.get("cube") or gen.core.step_for(gen.Space(study).box, gen.settings(study)))
        setup, res, size, part, before = gen.ENGINE["setup"](study, gen.kept(study), mat, step), None, 0.0, 1.0, None
        print("LOOK %s %s: %.2f g, safety in the run %.4g, %d faces, cube %.4g mm%s" % (
            n, r["title"], 1e3 * r["mass"], r["safety"] or 0, len(shape.Faces), step, ", EVERYTHING AT HALF SIZE" if half else ""), flush=True)
        for k in range(2 if half else more + 1):
            begun = time.time()
            away.clear()
            try:
                res = ssc.check_part(shape, setup, size, timeout=2400, like=None if half else res, part=part)
            except Exception as exc:
                print("LOOK   mesh %d: no answer after %.0f s: %s" % (k + 1, time.time() - begun, exc), flush=True)
                for c in (res or {}).get("cases") or ():  # (solved, but turned down: what it had measured all the same)
                    if str(c["id"]) in away:
                        s, at, edge = away[str(c["id"])]
                        print("LOOK   mesh %d, %s, turned down, but measured: OUTSIDE the rims %.5g MPa%s at %s, elements %.3g mm" % (
                            k + 1, c["label"], s, " (%+.1f %%)" % (100 * (s / before[str(c["id"])] - 1)) if (before or {}).get(str(c["id"])) else "",
                            [round(x, 4) for x in at], edge or 0), flush=True)
                        print("LOOK      %s: %s" % ([round(x, 4) for x in at], there_(shape, at)[:6]), flush=True)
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
            before = {i: a[0] for i, a in away.items()}
    if get("LOOK_OUT"):
        with open(get("LOOK_OUT"), "w") as f:
            json.dump(out, f, default=str)


try:
    look()
except BaseException:
    print("LOOK FAILED\n" + traceback.format_exc(), flush=True)
print("LOOK done", flush=True)
