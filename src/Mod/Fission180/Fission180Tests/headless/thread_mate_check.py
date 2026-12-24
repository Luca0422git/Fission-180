# SPDX-License-Identifier: LGPL-2.1-or-later
"""What an AI needs for a printed thread, in a real FreeCAD (the blind round of 2026-12-22: a jar
lid took eight searches for the looser fit, twelve turns to see whether it screws on, and was told
to be printed on its edge). Run by Fission180Tests/unit/test_thread_mate_freecad.py.

  clearance  thread {"clearance"}: every face that far off, the answer's play is the room measured
             on the solids; a parameter drives it; not for a drawn thread
  classes    a class, direction or standard there is none of is refused with the ones there are,
             on a thread and on a hole, and nothing changes
  mates      interference says in one call whether two threads go together and at which angle:
             right and left hand, upside down, along X, off the origin, one beside the other; at
             that angle the measured gap is the play it says; other pitch, other hand, too tight
  follows    press_pull "-thread_play" on a thread's faces follows its parameter, twice too
  timeline   get_timeline shows size, class, modeled or not and the clearance
  prints     check_print: upright threads print, and it says so; lying ones, a ceiling and a
             spring are judged as before
"""

import json
import os
import sys
import time
import traceback

import FreeCAD as App

V = App.Vector
_count = [0]
HOST = []


def check(ok, text):
    _count[0] += 1
    if not ok:
        print("thread mate BAD %s" % text, flush=True)
    return ok


def near(got, want, tol, text):
    return check(abs(got - want) <= tol, "%s: %.6f, wanted %.6f" % (text, got, want))


def do(tool, **args):
    from fission180.ai import executor

    return executor.run(tool, args, HOST[0])["text"]


def data(text):
    return json.loads(text[text.index("{") :])


def design():
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    do("new_design")
    return App.ActiveDocument


def threaded(name, internal, designation, size, at=(0, 0, 0), plane="XY", **options):
    """A shaft or a ring 8 mm long with a modeled thread, made by the tools; (body, answer)."""
    from fission180 import bodies

    place = {"kind": "cylinder", "height": 8, "x": at[0], "y": at[1], "offset": at[2]}
    if plane != "XY":
        place["plane"] = plane
    if internal:
        do("primitive", **dict(place, diameter=size + 10, operation="new_body", name=name))
        bore = size - 1.0825 * options.pop("pitch")
        do("primitive", **dict(place, diameter=bore, operation="cut"))
        faces = {"type": "cylinder", "radius": bore / 2.0, "count": 1}
    else:
        options.pop("pitch")
        do("primitive", **dict(place, diameter=size, operation="new_body", name=name))
        faces = {"type": "cylinder", "count": 1}
    text = do("thread", faces=faces, designation=designation, modeled=True, **options)
    check(text.startswith("Done"), "%s: %s" % (name, text[:300]))
    body = [b for b in bodies.solid_bodies(App.ActiveDocument) if b.Label == name][0]
    return body, text


def gap(a, b):
    from fission180 import bodies

    return bodies.global_shape(a).distToShape(bodies.global_shape(b))[0]


def clearance():
    from fission180 import bodies, thread, thread_mate

    design()
    do("set_parameter", name="thread_play", value="0.15 mm")
    bolt, text = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75, clearance="thread_play")
    check("It follows: clearance = thread_play" in text, text)
    step = bolt.Tip
    near(thread.face_offset(step), -0.15, 1e-9, "its faces")
    # the play told is the room to a standard nut: the profiles' own, measured on solids
    nut, said = threaded("Nut", True, "M12x1.75", 12, pitch=1.75)
    mate = thread_mate.of(bolt, nut)
    room = [r for _i, _n, r in thread_mate.standard_play(step)][0]
    check("Play: %.2f mm on each flank with a standard 6H nut on it" % room in text, text)
    near(mate.flank, room, 1e-9, "the play with that very nut")
    turned = bodies.global_shape(nut)
    turned.Placement = mate.placement().multiply(turned.Placement)
    found = bodies.global_shape(bolt).distToShape(turned)[0]
    near(found, min(mate.flank, mate.crest), 2e-3, "the room measured")
    text = do("set_parameter", name="thread_play", value="0.05 mm")
    near(thread.face_offset(bolt.Tip), -0.05, 1e-9, "the parameter drives it")
    text = do("edit_step", step=bolt.Tip.Name, set={"clearance": 0.1})
    near(thread.face_offset(bolt.Tip), -0.1, 1e-9, "edit_step clearance")
    check("Play: " in text and "Cut: " in text, "and says what came out: %s" % text)
    volume = nut.Shape.Volume
    text = do("edit_step", step=nut.Tip.Name, set={"clearance": -0.1})
    check("Nothing was changed" in text and "negative" in text, text)
    near(nut.Shape.Volume, volume, 1e-9, "a refusal")
    text = do("edit_step", step=nut.Tip.Name, set={"modeled": False})
    check(text.startswith("Done"), text)
    text = do("edit_step", step=nut.Tip.Name, set={"clearance": 0.1})
    check("modeled: true" in text, text)


def classes():
    from fission180 import thread

    doc = design()
    bolt, _text = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75)
    step, volume = bolt.Tip, bolt.Shape.Volume
    for change, words in (
        ({"thread_class": "loosest"}, "on a shaft: 4g, 4h"),
        ({"direction": "sideways"}, "right, left"),
        ({"standard": "metric"}, "ansi"),
    ):
        text = do("edit_step", step=step.Name, set=change)
        check("Nothing was changed" in text and words in text, "%s: %s" % (change, text))
    check(step.ThreadClass == "6g", step.ThreadClass)
    near(bolt.Shape.Volume, volume, 1e-9, "after the refusals")
    count = len(doc.Objects)
    faces = {"type": "cylinder", "count": 1}
    do("primitive", kind="cylinder", diameter=12, height=8, x=40, operation="new_body", name="B2")
    count = len(doc.Objects)
    text = do("thread", faces=faces, modeled=True, thread_class="loose")
    check("there is no thread class 'loose'" in text and "clearance" in text, text)
    check(len(doc.Objects) == count, "a refused thread leaves nothing")
    text = do("edit_step", step=step.Name, set={"thread_class": "8G"})  # (its counterpart: 8g)
    check(text.startswith("Done") and bolt.Shape.Volume < volume, text)
    check(thread.is_thread(bolt.Tip), "still its thread")
    do(
        "primitive",
        kind="box",
        x=60,
        length=20,
        width=20,
        height=10,
        operation="new_body",
        name="P",
    )
    top = {"normal": [0, 0, 1], "count": 1}
    hole = {
        "face": top,
        "at": [70, 10, 10],
        "tap_type": "tapped",
        "designation": "M6x1",
        "depth": 8,
    }
    text = do("hole", thread_class="loosest", **hole)
    check("no thread class 'loosest'" in text, "a hole: %s" % text)


def mates():
    from fission180 import bodies

    def ask(a, b):
        started = time.process_time()
        text = do("interference", bodies=[a.Name, b.Name])
        took = time.process_time() - started
        # (16.2 s once on a machine with work on every core, 2026-12-23. What this guards against, cutting one modeled
        # thread with the other, took about 35 s for each question: overlap_facts.py)
        check(took < 30.0, "it took %.1f s" % took)
        row = (data(text).get("threads") or [{}])[0]
        return text, row

    def fits(name, bolt, nut):
        """Said to fit at one turn; turned so by the very call it gives, the gap is there."""
        text, row = ask(bolt, nut)
        if not check(row.get("screws_on") is True, "%s: %s" % (name, text[:500])):
            return
        if not row["meshes_as_it_stands"]:
            check(gap(bolt, nut) == 0.0, "%s: they touch as they stand" % name)
            check("there nothing overlaps" in text, "%s: %s" % (name, text[:500]))
            answer = do("move_copy", **row["move_copy"])
            check(answer.startswith("Done"), "%s: %s" % (name, answer[:300]))
            text, row = ask(bolt, nut)
        check(row.get("meshes_as_it_stands") is True, "%s: %s" % (name, text[:500]))
        check(text.startswith("No bodies overlap"), "%s: %s" % (name, text[:300]))
        found = gap(bolt, nut)
        check(found > 0.15, "%s: %.3f mm all the way round, told %s" % (name, found, row))

    for name, options in (
        ("left, along X", {"direction": "left", "plane": "YZ", "at": (30, -20, 0)}),
        ("right", {}),
    ):
        design()
        bolt, _t = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75, clearance=0.1, **options)
        shift = dict(options)
        at = shift.pop("at", (0, 0, 0))
        nut, _t = threaded(
            "Nut", True, "M12x1.75", 12, (at[0], at[1], 2.0), pitch=1.75, clearance=0.1, **shift
        )
        fits(name, bolt, nut)
        if name == "right":  # the other way round, and the nut upside down
            text, row = ask(nut, bolt)
            check(row.get("screws_on") and row.get("meshes_as_it_stands"), "asked round: %s" % text)
            do("move_copy", bodies=[nut.Name], rx=180, pivot=[0, 0, 6.0])
            fits("upside down", bolt, nut)
            do("move_copy", bodies=[nut.Name], dx=40)
            text, row = ask(bolt, nut)
            check("their axes lie 40 mm apart" in text and "play" in text, text[:400])

    design()
    bolt, _t = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75)
    nut, _t = threaded("Fine", True, "M12x1.25", 12, pitch=1.25)
    text, row = ask(bolt, nut)
    check(row.get("screws_on") is False and "pitches differ (1.75 and 1.25 mm)" in text, text[:400])
    do("edit_step", step=nut.Tip.Name, set={"designation": "M12x1.75", "direction": "left"})
    text, row = ask(bolt, nut)
    check("left-hand" in text and row.get("screws_on") is False, text[:400])
    do("edit_step", step=nut.Tip.Name, set={"direction": "right"})
    do("press_pull", faces={"type": "bspline", "count": 4}, distance=0.2, offset_face=True)
    text, row = ask(bolt, nut)
    check("too tight, by" in text and row.get("screws_on") is False, text[:400])
    # something else in the way is told, too
    design()
    nut, _t = threaded("Nut", True, "M12x1.75", 12, (0, 0, 2.0), pitch=1.75, clearance=0.1)
    do("primitive", kind="cylinder", diameter=16, height=3, offset=7, operation="join")
    bolt, _t = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75, clearance=0.1)
    check(len(bodies.solid_bodies(App.ActiveDocument)) == 2, "two bodies")
    text, row = ask(bolt, nut)
    # (a slice of the bolt 1 mm high: between its root's and its crest's circle)
    near(row.get("overlap_there_mm3") or 0, 92.0, 18.0, "the bolt runs into the nut's cap")
    check(row.get("screws_on") is False and "other parts of them still overlap" in text, text[:500])
    text = do("check_design")
    check("only the angle is wrong" in text, "check_design: %s" % text[:500])


def follows():
    from fission180 import thread

    design()
    do("set_parameter", name="thread_play", value="0.1 mm")
    bolt, _t = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75)
    faces = {"type": "bspline", "count": 4}
    for times in (1, 2):
        text = do("press_pull", faces=faces, distance="-thread_play", offset_face=True)
        check("It follows: distance = -thread_play" in text, text)
        check("NOT following" not in text and "Play: " in text, text)
        near(thread.face_offset(bolt.Tip), -0.1 * times, 1e-9, "pulled %d times" % times)
    do("press_pull", faces=faces, distance=0.05, offset_face=True)
    near(thread.face_offset(bolt.Tip), -0.15, 1e-9, "and once by a number")
    do("set_parameter", name="thread_play", value="0.12 mm")
    near(thread.face_offset(bolt.Tip), -0.19, 1e-9, "all of it follows")
    check(bolt.Shape.isValid(), "valid")
    do("undo")
    near(thread.face_offset(bolt.Tip), -0.15, 1e-9, "one undo")


def timeline():
    design()
    bolt, _t = threaded("Bolt", False, "M12x1.75", 12, pitch=1.75, clearance=0.1)
    do("primitive", kind="cylinder", diameter=6, height=8, x=40, operation="new_body", name="Pin")
    faces = {"type": "cylinder", "count": 1}
    do("thread", faces=faces, direction="left", full_length=False, length=5)
    rows = [r for r in data(do("get_timeline"))["steps"] if r["kind"] == "thread"]
    want = "M12x1.75 6g, cut, its faces moved -0.1 mm (clearance 0.1)"
    check(rows[0].get("where") == want and "values" not in rows[0], "modeled: %s" % rows[0])
    check(rows[1].get("where") == "M6x1 6g, drawn only, left-hand", "drawn: %s" % rows[1])
    check(rows[1].get("values") == {"Length": 5, "Offset": 0}, "part length: %s" % rows[1])
    do("set_parameter", name="thread_play", value="0.2 mm")
    do("edit_step", step=rows[0]["id"], set={"clearance": "thread_play"})
    row = [r for r in data(do("get_timeline"))["steps"] if r["kind"] == "thread"][0]
    told = row.get("values", {}).get("Faces Moved", {})
    check(told.get("value") == -0.2 and "thread_play" in told.get("expression", ""), row)
    one = {"type": "bspline", "near": [5.9, 0, 3], "count": 1}
    do("activate", target=bolt.Name)
    text = do("press_pull", faces=one, distance=-0.05, offset_face=True)
    check(text.startswith("Done"), text)
    row = [r for r in data(do("inspect_design"))["timeline"] if r["id"] == rows[0]["id"]][0]
    check("some of its faces moved" in row.get("where", ""), "one side more: %s" % row)


def prints():
    design()
    lid, _t = threaded("Lid", True, "M64x4", 64, pitch=4, clearance=0.2)
    do("primitive", kind="cylinder", diameter=74, height=3, offset=-3, operation="join")
    text = do("check_print", bodies=[lid.Name])
    row = data(text)["bodies"][0]
    check(row["supports_mm2"] == 0 and "better" not in row, "the lid: %s" % text)
    check("the flanks of its upright thread need none" in text, text)
    text = do("check_print", bodies=[lid.Name], up=[0, 0, -1])
    row = data(text)["bodies"][0]
    near(row["supports_mm2"], 2960.0, 150.0, "upside down: its ceiling: %s" % text)
    check(row["better"]["up"] == "+Z", "and which way is better: %s" % text)
    text = do("check_print", bodies=[lid.Name], up=[1, 0, 0])
    check(data(text)["bodies"][0]["supports_mm2"] > 200, "on its edge: %s" % text)
    design()
    do("coil", diameter=40, revolutions=3, height=30, section_size=5, operation="new_body")
    text = do("check_print")
    check(
        "thread" not in text and data(text)["bodies"][0]["supports_mm2"] > 100, "a coil: %s" % text
    )


CASES = (clearance, classes, mates, follows, timeline, prints)


def main():
    from fission180.ai import headless

    HOST.append(headless.HeadlessHost())
    wanted = os.environ.get("CASES", "").split()
    for case in CASES:
        if wanted and case.__name__ not in wanted:
            continue
        started = time.time()
        try:
            case()
        except Exception:
            check(False, "%s stopped: %s" % (case.__name__, traceback.format_exc()[-900:]))
        took = (time.time() - started, time.process_time())
        print("\nthread mate case %s %.0f s, %.0f s of work so far" % ((case.__name__,) + took))
    print("\nthread mate done %d" % _count[0], flush=True)
    sys.stdout.flush()
    os._exit(0)
