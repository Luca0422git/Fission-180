# SPDX-License-Identifier: LGPL-2.1-or-later
"""Joints on a part inside a pasted copy (0.1.0-beta.4.5.1): real FreeCAD, no window; run by
Fission180Tests/unit/test_copy_joint_freecad.py. Prints "copy joint check BAD <what>" for
every failed check and "copy joint check done <n>" at the end.

Fusion: every occurrence of a subassembly is flexible; a joint on a part inside one copy
moves that part. The design is Fission180Tests/fixtures/make_old_copy_joint.py's (Base
grounded, Stator with Housing and Bolt, its copy Stator:2 at x -200, a Rigid joint from the
copy's Bolt onto Base's top face).

1 Built with today's code: the copy is flexible; the joint's part is the copy's Bolt, not
  the copy; the copy's Bolt moved onto Base (x 47..53, y 47..53), the copy's Housing stayed
  at x -200, the original's parts stayed.
2 copy_joint_v1.FCStd (saved by the code before, 1d2b2360): the copy is not flexible; the
  joint still moves the WHOLE copy: after it is moved away and solved again, Bolt and Housing
  are back where they were saved (47, 47 and 40, 40), together.
"""

import os

import FreeCAD as App

from fission180 import bodies, components, instances, joints
from Fission180Tests.fixtures import make_old_copy_joint as m

_count = [0]
V = App.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(os.path.dirname(HERE), "fixtures", m.FILE)


def _print(ok, what, detail=""):
    _count[0] += 1
    print(
        "copy joint check %s %s %s" % ("ok" if ok else "BAD", what, "" if ok else detail),
        flush=True,
    )


def _min(body):
    b = bodies.global_shape(body).BoundBox
    return (round(b.XMin, 4), round(b.YMin, 4), round(b.ZMin, 4))


def _rows(copy):
    return {
        instances.nested_source(x).Label: x
        for x in copy.Group
        if components.is_component(x) and instances.nested_source(x) is not None
    }


def fresh():
    doc = App.newDocument("CopyJointNew")
    doc.UndoMode = 1
    made = m.build(doc)
    copy = made["copy"]
    holder = _rows(copy)["Bolt"]
    _print(bool(getattr(copy, instances.FLEXIBLE, False)), "1 a new pasted copy is flexible")
    _print(joints.is_part(holder), "1 the copy's Bolt is a part for joints")
    _print(joints.part1(made["joint"]) is holder, "1 the joint moves the copy's Bolt",
           joints.part1(made["joint"]).Label)
    _print(_min(made["copy_bolt_body"]) == (47.0, 47.0, 0.0), "1 the copy's Bolt on Base",
           _min(made["copy_bolt_body"]))
    _print(_min(made["copy_housing_body"]) == (-200.0, 0.0, 0.0), "1 the copy's Housing stayed",
           _min(made["copy_housing_body"]))
    original = components.bodies_in(doc, _src(doc, "Bolt"))[0]
    _print(_min(original) == (-93.0, 7.0, 0.0), "1 the original's Bolt stayed", _min(original))
    App.closeDocument(doc.Name)


def _src(doc, label):
    return [o for o in components.list_components(doc) if o.Label == label][0]


def old_file():
    doc = App.openDocument(FIXTURE)
    doc.UndoMode = 1
    doc.recompute()
    copy = [p for p in components.list_components(doc) if instances.is_instance(p)][0]
    rows = _rows(copy)
    bolt = components.bodies_in(doc, rows["Bolt"])[0]
    housing = components.bodies_in(doc, rows["Housing"])[0]
    joint = [o for o in doc.Objects if joints.is_joint(o)][0]
    _print(not getattr(copy, instances.FLEXIBLE, False), "2 the old copy is not flexible")
    _print(not joints.is_part(rows["Bolt"]), "2 its Bolt is no part of its own")
    _print(joints.part_of(bolt) is copy, "2 a pick on its Bolt is the whole copy")
    _print(joints.part1(joint) is copy, "2 the joint moves the whole copy")
    _print((_min(bolt), _min(housing)) == ((47.0, 47.0, 0.0), (40.0, 40.0, 0.0)),
           "2 opened where saved", (_min(bolt), _min(housing)))
    copy.Placement = App.Placement(V(-300, 0, 0), App.Rotation())
    doc.recompute()
    code = joints.solve(doc)
    doc.recompute()
    _print(code == 0, "2 solved", code)
    _print((_min(bolt), _min(housing)) == ((47.0, 47.0, 0.0), (40.0, 40.0, 0.0)),
           "2 the whole copy back on Base, Bolt and Housing together", (_min(bolt), _min(housing)))
    App.closeDocument(doc.Name)


def main():
    # as the app sets it (theme.py): Fission 180 runs the solver itself, with nested parts
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool(
        "SolveOnRecompute", False
    )
    fresh()
    old_file()
    print("copy joint check done %d" % _count[0], flush=True)


if __name__ == "__main__":
    main()
