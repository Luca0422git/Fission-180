# SPDX-License-Identifier: LGPL-2.1-or-later
"""The document side of the Electronics workspace (fission180/electronics.py) in real FreeCAD, no window; run by
Fission180Tests/unit/test_electronics_freecad.py:

    freecadcmd -c "from Fission180Tests.headless import elec_document_check as c; c.main()"

create, edit, undo, redo, save, reopen, an exception inside an edit, two designs, edits inside edits, a copy of the
document, an open undo step joined, watchers and followers, what the file holds, a design an older version saved.
Prints "[Fission 180] electronics document ok|BAD <what>" and "[Fission 180] electronics document done <n>"."""

import os
import tempfile
import time

import FreeCAD as App

from fission180 import electronics, timeline_ops, transactions, undo_fast
from fission180.ecad import model, store
from fission180.ecad.units import MM

_count = [0]


def say(ok, what, detail=""):
    _count[0] += 1
    print(
        "[Fission 180] electronics document %s %s%s"
        % ("ok" if ok else "BAD", what, " (%s)" % (detail,) if str(detail) and not ok else ""),
        flush=True,
    )


def new_doc(name="Elec"):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    return doc


def track(x, net="A"):
    return model.Track(0, 0, x * MM, 0, net=net)


def lengths(obj):
    return [one.x2 // MM for one in electronics.read(obj).board.tracks]


def edits():
    doc = new_doc()
    box = doc.addObject("Part::Box", "Other")
    doc.recompute()
    doc.clearUndos()
    obj = electronics.create(doc, "Lamp")
    say(doc.UndoNames == ["New Electronics Design"], "create is one undo step", doc.UndoNames)
    say(electronics.designs(doc) == [obj] and obj.Label == "Lamp", "the design is found by its kind")
    say("Touched" not in obj.State, "a new design waits for no recompute", obj.State)
    say(obj.Name not in [o.Name for o, _b in timeline_ops.steps(doc)], "it is no step of the timeline")
    say(timeline_ops.steps(doc) and box.Name in [o.Name for o, _b in timeline_ops.steps(doc)], "the others still are")

    with electronics.edit(obj, "Route") as design:
        design.board.tracks.append(track(1))
    say(doc.UndoNames[:1] == ["Route"] and doc.UndoCount == 2, "an edit is one undo step", doc.UndoNames)
    with electronics.edit(obj, "Nothing"):
        pass
    say(doc.UndoCount == 2, "an edit that changed nothing leaves no undo step", doc.UndoNames)
    say(App.getActiveTransaction() is None, "and none open", App.getActiveTransaction())
    with electronics.edit(obj, "Route", ["board_tracks"]) as design:
        design.board.tracks.append(track(2))
        design.board.vias.append(model.Via(5 * MM, 0))  # (not named: a mistake of the caller's)
    electronics.forget(obj)
    say(lengths(obj) == [1, 2] and not electronics.read(obj).board.vias, "only the sections named are written")
    say("Touched" not in obj.State, "an edit asks for no recompute", obj.State)

    heard = []
    electronics.watch(lambda o, s: heard.append((o.Name, sorted(s), lengths(o))))
    try:
        doc.undo()
        say(lengths(obj) == [1], "undo", lengths(obj))
        doc.redo()
        say(lengths(obj) == [1, 2], "redo", lengths(obj))
        say([h[2] for h in heard] == [[1], [1, 2]], "a watcher hears of undo and redo once, with the design as it is", heard)
        with electronics.edit(obj, "Two") as design:
            design.board.tracks.append(track(3))
            design.board.vias.append(model.Via(5 * MM, 0))
        del heard[:]
        doc.undo()
        say(heard == [(obj.Name, ["board_tracks", "board_vias"], [1, 2])], "two sections undone: heard of once", heard)
        doc.redo()
        doc.undo()
    finally:
        del electronics._WATCHERS[:]
    doc.recompute()
    before = undo_fast.touched(doc)
    say(not before, "nothing is out of date after an undo and a recompute", before)

    # -- an exception
    try:
        with electronics.edit(obj, "Fails") as design:
            design.board.tracks.append(track(9))
            design.board.tracks[0].x2 = 77 * MM
            raise RuntimeError("no")
    except RuntimeError:
        pass
    say(lengths(obj) == [1, 2], "an exception takes everything back", lengths(obj))
    say(doc.UndoNames[0] == "Route" and App.getActiveTransaction() is None, "and leaves no undo step", doc.UndoNames)

    # -- edits inside edits
    count = doc.UndoCount
    with electronics.edit(obj, "Outer", ["board_tracks"]) as design:
        design.board.tracks.append(track(3))
        with electronics.edit(obj, "Inner", ["board_vias"]) as same:
            say(same is design, "the inner edit has the same design")
            same.board.vias.append(model.Via(1 * MM, 0))
    electronics.forget(obj)
    say(lengths(obj) == [1, 2, 3] and len(electronics.read(obj).board.vias) == 1, "both are written")
    say(doc.UndoCount == count + 1 and doc.UndoNames[0] == "Outer", "as one undo step", doc.UndoNames)
    refused = ""
    try:
        with electronics.edit(obj, "Outer") as design:
            design.board.tracks.append(track(4))
            try:
                with electronics.edit(obj, "Inner"):
                    design.board.tracks.append(track(5))
                    raise ValueError("inner")
            except ValueError:
                pass
    except ValueError as exc:
        refused = str(exc)
    say(refused == "inner" and lengths(obj) == [1, 2, 3], "a failed inner edit takes the outer one back", (refused, lengths(obj)))
    with electronics.edit(obj, "Goes on"):
        pass
    say(not electronics.editing(obj), "and the design can be edited again")

    # -- the undo step somebody has open
    count = doc.UndoCount
    with transactions.undo_step(doc, "AI: a tool"):
        box.Length = 20
        with electronics.edit(obj, "Route") as design:
            design.board.tracks.append(track(4))
        box.Width = 30
    say(doc.UndoCount == count + 1 and doc.UndoNames[0] == "AI: a tool", "an open undo step is joined", doc.UndoNames)
    doc.undo()
    say(lengths(obj) == [1, 2, 3] and box.Length.Value == 10, "and undone as a whole")
    heard = []
    electronics.watch(lambda o, s: heard.append(lengths(o)))
    try:
        with transactions.undo_step(doc, "AI: breaks"):
            with electronics.edit(obj, "Route") as design:
                design.board.tracks.append(track(8))
            raise RuntimeError("later")
    except RuntimeError:
        pass
    del electronics._WATCHERS[:]
    say(lengths(obj) == [1, 2, 3], "a step that fails later takes the edit back", lengths(obj))
    say(heard == [[1, 2, 3, 8], [1, 2, 3]], "and the watcher hears of it", heard)

    # -- followers
    def grow(o, design, sections):
        if "board_tracks" in sections:
            box.Height = 10 * len(design.board.tracks)
            design.link.component = "Board"
            return ["design"]

    electronics.follow(grow)
    try:
        with electronics.edit(obj, "Route", ["board_tracks"]) as design:
            design.board.tracks.append(track(4))
    finally:
        electronics.unfollow(grow)
    electronics.forget(obj)
    say(box.Height.Value == 40 and electronics.read(obj).link.component == "Board", "a follower changes both")
    doc.undo()
    say(box.Height.Value == 10 and electronics.read(obj).link.component == "", "in the same undo step")

    def refuse(o, design, sections):
        raise electronics.ElectronicsError("the board is jointed")

    electronics.follow(refuse)
    said = ""
    try:
        with electronics.edit(obj, "Route") as design:
            design.board.tracks.append(track(4))
    except electronics.ElectronicsError as exc:
        said = str(exc)
    finally:
        electronics.unfollow(refuse)
    say(said == "the board is jointed" and lengths(obj) == [1, 2, 3], "a follower that raises refuses the edit")
    return doc, obj


def two(doc, obj):
    other = electronics.create(doc, "Radio", copper=4)
    with electronics.edit(other, "Route") as design:
        design.board.tracks.append(track(50))
    say(electronics.designs(doc) == [obj, other], "two designs, the oldest first")
    say(lengths(obj) == [1, 2, 3] and lengths(other) == [50], "each with its own board")
    say(electronics.read(other).board.copper == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], "four layers")
    with electronics.edit(other, "Rename") as design:
        design.name = "Wireless"
    say(other.Label == "Wireless", "a new name is the object's too", other.Label)
    doc.undo()
    say(other.Label == "Radio" and electronics.read(other).name == "Radio", "and undone", other.Label)


def files(doc, obj):
    folder = tempfile.mkdtemp(prefix="fission180-elec-")
    path = os.path.join(folder, "Lamp.FCStd")
    with electronics.edit(obj, "Text") as design:
        design.schematic.top.title.title = 'Größe "10 µF" & <b> \\ \n next'
        design.extra["later"] = {"a": [1, 2.5]}
    want = store.dump(electronics.read(obj))
    doc.recompute()
    doc.saveAs(path)
    names = [one.Name for one in electronics.designs(doc)]
    App.closeDocument(doc.Name)
    say(not electronics._CACHE, "a closed document leaves nothing in memory", list(electronics._CACHE))
    doc = App.openDocument(path)
    say([one.Name for one in electronics.designs(doc)] == names, "both are there after opening")
    obj = doc.getObject(names[0])
    say(type(obj.Proxy).__name__ == "ElecDesignProxy", "with their Python part", obj.Proxy)
    say(store.dump(electronics.read(obj)) == want, "every section is as it was saved")
    say(not undo_fast.touched(doc), "nothing is out of date after opening", undo_fast.touched(doc))
    doc.UndoMode = 1
    with electronics.edit(obj, "Route") as design:
        design.board.tracks.append(track(4))
    doc.undo()
    say(lengths(obj) == [1, 2, 3], "edit and undo after opening")

    # -- a copy of the document, both open
    copy = os.path.join(folder, "Copy.FCStd")
    doc.saveCopy(copy)
    second = App.openDocument(copy)
    twin = electronics.designs(second)[0]
    with electronics.edit(twin, "Route") as design:
        design.board.tracks.append(track(7))
    say(lengths(obj) == [1, 2, 3] and lengths(twin) == [1, 2, 3, 7], "a copy of the document is a design of its own")
    made = second.copyObject(twin)
    with electronics.edit(made, "Route") as design:
        design.board.tracks.append(track(8))
    say(lengths(twin) == [1, 2, 3, 7] and lengths(made) == [1, 2, 3, 7, 8], "a copy of the object too", lengths(twin))
    App.closeDocument(second.Name)

    # -- deleted and brought back
    doc.openTransaction("Delete")
    doc.removeObject(obj.Name)
    doc.commitTransaction()
    say(len(electronics.designs(doc)) == 1, "deleted")
    doc.undo()
    obj = doc.getObject(names[0])
    say(obj is not None and lengths(obj) == [1, 2, 3], "and back with Undo")
    with electronics.edit(obj, "Route") as design:
        design.board.tracks.append(track(4))
    say(lengths(obj) == [1, 2, 3, 4], "and alive")
    doc.undo()

    # -- the texts of a newer version, and broken ones: said in words
    whole = obj.Elec_design
    for text, what in (('{"format":99}', "newer Fission 180"), ("{broken", "")):
        obj.Elec_design = text
        said = ""
        try:
            electronics.read(obj)
        except electronics.ElectronicsError as exc:
            said = str(exc)
        say(said and what in said, "a file that cannot be read is said in words", said)
    obj.Elec_design = whole
    say(lengths(obj) == [1, 2, 3], "and a text put back is read again")

    # -- an older version saved it without its Python part
    from fission180 import adopt

    obj.Proxy = None
    say(adopt.adopt(doc) == [obj.Name] and lengths(obj) == [1, 2, 3], "a design an older version saved is alive again")
    App.closeDocument(doc.Name)
    again = App.openDocument(path)
    say(lengths(electronics.designs(again)[0]) == [1, 2, 3], "the same name opened again is read from its file")
    App.closeDocument(again.Name)


def big():
    """A board of 300 parts and 6000 tracks: what one edit costs (told, not judged)."""
    doc = new_doc("Big")
    obj = electronics.create(doc, "Big")
    with electronics.edit(obj, "Fill") as design:
        for n in range(6000):
            design.board.tracks.append(track(n % 200))
        for n in range(300):
            one = model.BoardFootprint(name="R_0603", x=n * MM)
            one.pads = [model.Pad(str(k), layers=["F.Cu"]) for k in range(8)]
            design.board.footprints.append(one)
    started = time.perf_counter()
    with electronics.edit(obj, "Move", ["board_footprints"]) as design:
        design.board.footprints[5].x += MM
    some = time.perf_counter() - started
    started = time.perf_counter()
    with electronics.edit(obj, "Move") as design:
        design.board.footprints[5].x += MM
    say(some < 5, "a big board is written")
    print(
        "[Fission 180] electronics document took %.0f ms for one part moved, %.0f ms when all sections are compared"
        % (some * 1000, (time.perf_counter() - started) * 1000)
    )
    App.closeDocument(doc.Name)


def main():
    try:
        doc, obj = edits()
        two(doc, obj)
        files(doc, obj)
        big()
    except Exception:
        import traceback

        say(False, "stopped", traceback.format_exc())
    print("[Fission 180] electronics document done %d" % _count[0], flush=True)
