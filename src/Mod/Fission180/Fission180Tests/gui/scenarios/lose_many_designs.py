# SPDX-License-Identifier: LGPL-2.1-or-later
"""A project of 3000 designs in the Data Panel (never-lose-work, 2026-12-22): 1200 in one folder,
the others in 60 folders, every tenth one using a design of another folder, two projects (places
of the same computer) with files of the same name.

  1. The big folder is listed, sorted, and stays usable: no step holds the window long.
  2. Search finds by words in every folder, and says where each is.
  3. A folder of 30 designs that 180 others use is renamed: all of them find it.
  4. Two folders with a design of the same name: each card opens its own file.
"""

import os
import shutil
import tempfile
import time

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from Fission180Tests.gui import harness as h

PREFS = "User parameter:BaseApp/Preferences/Mod/Fission180/Files"
# generous: this only has to catch something that grows with every file (seconds)
LIST_S, SEARCH_S, RENAME_S = 3.0, 4.0, 15.0
s = {}


def timed(what, limit, work):
    start = time.perf_counter()
    result = work()
    took = time.perf_counter() - start
    h.check("%s within %g s" % (what, limit), took < limit, "%.2f s" % took)
    print("[Fission 180] many designs: %s: %.2f s" % (what, took), flush=True)
    return result


def at(*parts):
    return os.path.join(s["project"], *parts)


def box_file(name, length):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("PartDesign::AdditiveBox", "Box")
    body.addObject(box)
    box.Length, box.Width, box.Height = length, 10, 5
    doc.recompute()
    path = os.path.join(s["made"], name + ".FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    return path


def setup():
    Gui.activateWorkbench("Fission180Workbench")
    from fission180 import versions, versions_ui

    s["project"] = tempfile.mkdtemp(prefix="fission180-many-")
    s["made"] = tempfile.mkdtemp(prefix="fission180-many-made-")
    App.ParamGet(PREFS).SetString("ProjectFolder", s["project"])
    App.ParamGet(PREFS).SetBool("UseGit", False)
    plain = box_file("Plain", 20)
    xml = versions.read_design_xml(plain)
    user = os.path.join(s["made"], "User.FCStd")
    shutil.copyfile(plain, user)
    # (a design that uses Group 00/Part 0-07: the link as FreeCAD writes it)
    link = '<XLink file="../Group 00/Part 0-07.FCStd" name="Body"/>'
    versions.write_design_xml(user, xml.replace("</Document>", link + "</Document>"))
    os.makedirs(at("Everything"))
    for i in range(1200):
        shutil.copyfile(plain, at("Everything", "Screw M%d long %04d.FCStd" % (i % 9 + 2, i)))
    for g in range(60):
        os.makedirs(at("Group %02d" % g))
        for i in range(30):
            source = user if g and i % 10 == 0 else plain
            shutil.copyfile(source, at("Group %02d" % g, "Part %d-%02d.FCStd" % (g, i)))
    for folder, length in (("Left", 11), ("Right", 22)):
        os.makedirs(at(folder))
        shutil.copyfile(box_file("Arm", length), at(folder, "Arm.FCStd"))
    versions_ui.show_panel()
    s["panel"] = versions_ui.panel()
    timed("the project folder", LIST_S, lambda: s["panel"].set_folder(s["project"]))


setup.timeout_s = 120


def big_folder():
    panel = s["panel"]
    timed("1200 designs listed", LIST_S, lambda: panel.set_folder(at("Everything")))
    h.check("1 all of them are there", panel.list.count() == 1200, panel.list.count())
    names = [os.path.basename(p) for p in shown(panel)[:3]]
    s["first"] = shown(panel)[0]
    h.check("1 sorted by name", names == sorted(names, key=str.lower), names)
    timed("listed again (a refresh)", LIST_S, panel.refresh)


def shown(panel):
    from fission180 import data_panel_ui

    return [panel.list.item(i).data(data_panel_ui.ROLE)[1] for i in range(panel.list.count())]


big_folder.done = lambda: s["panel"].has_thumbnail(s["first"]) is not None
big_folder.done_what = "the first cards"


def search():
    panel = s["panel"]
    panel.set_folder(s["project"])
    timed("the search for 'part 7-1'", SEARCH_S, lambda: type_search("part 7-1"))


def type_search(text):
    box = s["panel"].search
    box.setText(text)
    box.returnPressed.emit()


search.done = lambda: len(shown(s["panel"])) == 60
search.done_what = "the 60 designs with 7-1 in the name (Part 7-1x, 17-1x ... 57-1x)"


def searched():
    panel = s["panel"]
    found = [os.path.relpath(p, s["project"]).replace(os.sep, "/") for p in shown(panel)]
    want = ["Group %02d/Part %d-%d.FCStd" % (g, g, i) for g in range(7, 60, 10) for i in range(10, 20)]
    h.check("2 found in their folders", sorted(found) == sorted(want), found[:12])
    type_search("arm")


searched.done = lambda: len(shown(s["panel"])) == 2
searched.done_what = "both designs called Arm"


def same_names():
    from fission180 import versions_ui

    panel = s["panel"]
    paths = shown(panel)
    h.check("4 both Arms", paths == [at("Left", "Arm.FCStd"), at("Right", "Arm.FCStd")], paths)
    texts = [panel.list.item(i).toolTip() for i in range(2)]
    h.check("4 the cards say which is which", "Left" in texts[0] and "Right" in texts[1], texts)
    for path, length in zip(paths, (11, 22)):
        doc = versions_ui.open_design(path)
        got = doc.getObject("Box").Length.Value
        h.check("4 %s opens its own" % os.path.relpath(path, s["project"]), got == length, got)
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    type_search("")
    panel.set_folder(s["project"])


def rename():
    from fission180 import versions, versions_ui

    timed(
        "3 a folder 177 designs use renamed",
        RENAME_S,
        lambda: versions_ui.rename_folder(at("Group 00"), at("Common")),
    )
    users = [p for p in versions.designs_of(s["project"]) if uses(p) == [at("Common", "Part 0-07.FCStd")]]
    h.check("3 all of them find it", len(users) == 177, len(users))


def uses(path):
    from fission180 import versions

    return versions.link_targets(versions.read_design_xml(path), os.path.dirname(path))


def finish():
    App.newDocument("Scratch")
    shutil.rmtree(s["project"], ignore_errors=True)
    shutil.rmtree(s["made"], ignore_errors=True)


h.run("lose_many_designs", [setup, big_folder, search, searched, same_names, rename, finish], paced_by="state")
