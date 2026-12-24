"""One saved body's verdict anew, no search: the check, and finer meshes as long as the program itself asks for them
(shape_study_core.once_more / together, as shape_study._checked_well). AGAIN=file name, OUT=folder. Nothing of the program is changed."""
import json, os, sys, time, traceback
import FreeCAD as App
OUT, HERE, name = os.environ["OUT"], os.environ["BODIES"], os.environ["AGAIN"]


def plain(x):
    if isinstance(x, dict):
        return {str(k): plain(v) for k, v in x.items() if k not in ("shape", "sizes")}
    if isinstance(x, (list, tuple)):
        return [plain(v) for v in x]
    return x if isinstance(x, (int, float, str, bool, type(None))) else str(x)[:120]


def main():
    from fission180 import generative as gen, shape_study_check as ssc, shape_study_core as score, shape_study_creases as creases
    from Fission180Tests.headless import generative_real_check as c
    bracket = name == "again-bracket"
    if not bracket:
        gen.core.DETAILS["draft"] = c.COARSE
    doc = App.openDocument(os.path.join(HERE, name + ".FCStd")); study = gen.studies(doc)[0]
    if bracket:
        import gzip, Part
        with gzip.open(os.path.join(HERE, "again-bracket-body1.brep.gz"), "rt") as f:
            shape = Part.Shape(); shape.importBrepFromString(f.read())
        shape, row = shape.Solids[0], {"title": "body 1", "mass": 0, "material": None, "safety": None}
        goal, wanted, movement = {}, 1.1, 0.0
    else:
        row = gen.rows(study)[0]
        shape = gen.solid_of(doc.getObject(row["name"])); goal = row.get("goal"); wanted = movement = None
    found = gen.materials(study); mat = next((x for x in found if x["name"] == row["material"]), found[0])
    step = float(row.get("cube") or gen.core.step_for(gen.Space(study).box, gen.settings(study)))
    wish = gen.settings(study)
    if wanted is None:
        wanted, movement = 2.0, 0.0  # (asked: again-bodies.md, all seven)
    print("AGAIN %s: MEANS %s, asked %g, settings %s, row keys %s" % (name, getattr(creases, "MEANS", None), wanted, plain(wish), sorted(row)), flush=True)
    setup = gen.ENGINE["setup"](study, gen.kept(study), mat, step)
    answers, failed, out, size, like = [], None, {"name": name, "faces": len(shape.Faces), "mass": 1e-6 * shape.Volume * float(mat["density"]), "old": row.get("safety"), "meshes": []}, 0.0, None
    begun = time.time()
    while not answers or score.once_more(answers, wanted, movement):
        at = time.time()
        try:
            res = ssc.check_part(shape, setup, size, timeout=3000, like=like)
        except Exception as exc:
            failed = str(exc); print("AGAIN %s mesh %d: no answer after %.0f s: %s" % (name, len(answers) + 1, time.time() - at, exc), flush=True)
            out["failed"] = failed
            break
        answers.append(res); like = res; size = score.FINER * (res["element"] or res["usual"])
        out["meshes"].append(dict(plain(dict(res)), took=round(time.time() - at, 1)))
        print("AGAIN %s mesh %d: %s nodes, %.0f s, safety %.4f, surely %s, open %s, rough %s" % (
            name, len(answers), res["nodes"], time.time() - at, res["safety"], res.get("surely"), res.get("open"), res.get("rough")), flush=True)
        for k in res["cases"]:
            print("AGAIN    case %s: %s" % (k["label"], plain({a: b for a, b in k.items() if a not in ("label", "places")})), flush=True)
    out["seconds"] = round(time.time() - begun, 1)
    if answers:
        final = score.together(answers, wanted, movement, failed)
        state, text = score.verdict(final, wanted, movement)
        out.update(state=state, text=text, tone=score.tone({"state": state, "text": text, "new": dict(final), "wanted": wanted, "met": True}),
                   final=plain(dict(final)))
        out["bound"] = score.only_by_a_bound(final, wanted, movement)
        out["cases"] = []
        for i, k in enumerate(final["cases"]):  # each load case: the lowest of all meshes, as together() takes the body's
            each = [next((x for x in a["cases"] if x["id"] == k["id"]), None) for a in answers]
            low = min((x for x in each if x), key=lambda x: x["safety"])
            out["cases"].append(dict(label=k["label"], safety=low["safety"], surely=low.get("surely"), open=low.get("open"), at=plain(low["at"]), where=low["where"],
                                     bound=score.only_by_a_bound(low, wanted, 0.0), by_mesh=[x and x["safety"] for x in each]))
            print("AGAIN %s CASE %s" % (name, out["cases"][-1]), flush=True)
        print("AGAIN %s BOUND %s" % (name, out["bound"]), flush=True)
        print("AGAIN %s VERDICT %s (%s): counted %.4f, surely %s, open %s, %d meshes, %.0f s: %s" % (
            name, out["tone"], state, final["safety"], final.get("surely"), final.get("open"), len(answers), out["seconds"], text), flush=True)
    with open(os.path.join(OUT, name + ".json"), "w") as f:
        json.dump(out, f, indent=1)


try:
    main()
except BaseException:
    print("AGAIN FAILED %s\n%s" % (name, traceback.format_exc()), flush=True)
print("AGAIN done", flush=True)
