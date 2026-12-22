# SPDX-License-Identifier: LGPL-2.1-or-later
"""A design's joints as one mechanism (mechanism_core.py has the maths): which parts move
together, read from the document and written back to it.

Used where one joint at a time is not enough: Component Drag of a part that hangs on several
joints or in a closed loop (joints_drag.py), and joints that are locked.

A mechanism is the parts that can move together: chained by joints, tied by motion links, or
one inside the other. Grounded components are its fixed body (a group nothing grounds is held
by the part it hangs on, joints.anchor_of); parts held together by rigid joints and rigid
groups are one body. Joints that are suppressed, rolled back by the history marker or without
their geometry are not in it. Spec: docs/fission180/parity/joints.md, "Dragging a mechanism"."""

import FreeCAD as App

from . import joints, warn

try:
    import numpy as np

    from . import mechanism_core as core
except Exception as _exc:  # pragma: no cover (numpy comes with every FreeCAD build)
    np = core = None
    warn("mechanisms are dragged one joint at a time: %s" % _exc)

WORLD = ""  # the fixed body's name


def to_matrix(plc):
    m = plc.toMatrix()
    return np.array(
        [
            [m.A11, m.A12, m.A13, m.A14],
            [m.A21, m.A22, m.A23, m.A24],
            [m.A31, m.A32, m.A33, m.A34],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def from_matrix(f):
    return App.Placement(App.Matrix(*[float(v) for v in f.ravel()]))


class _Groups:
    """Which names belong together."""

    def __init__(self):
        self.up = {}

    def find(self, name):
        while self.up.get(name, name) != name:
            name = self.up[name]
        return name

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.up[a] = b


def _links(doc):
    return [x for x in joints.active_links(doc) if not _is_slot_helper(x)]


def _is_slot_helper(link):
    return getattr(link, joints.PROPS["role"], "") == joints.HELPER_ROLE


def _is_rigid(link):
    return joints.is_helper(link) or joints.fusion_type(link) == "rigid"


def _motion_links(doc):
    out = []
    for link in joints.motion_links(doc):
        if getattr(link, "Suppressed", False) or joints.rolled_back(link):
            continue
        if link.Joint1 is not None and link.Joint2 is not None:
            out.append(link)
    return out


class Mechanism:
    """The mechanism `part` is in. Raises joints.JointError when it cannot be read."""

    def __init__(self, part):
        if core is None:
            raise joints.JointError("numpy is missing: no whole mechanism can be moved.")
        doc = part.Document
        self.doc = doc
        self.part = part
        links = _links(doc)
        ties = _motion_links(doc)
        found = {}
        for link in links:
            for p in (joints.part1(link), joints.part2(link)):
                found[p.Name] = p
        found.setdefault(part.Name, part)
        grounded = {
            g.ObjectToGround.Name for g in joints.grounds(doc) if g.ObjectToGround is not None
        }
        anchor = joints.anchor_of(part)
        if anchor is not None:
            grounded.add(anchor.Name)
        # one body: what rigid joints hold together; what is held to the ground is the ground
        stiff = _Groups()
        for name in grounded & set(found):
            stiff.join(name, WORLD)
        for link in links:
            if _is_rigid(link):
                stiff.join(joints.part1(link).Name, joints.part2(link).Name)
        world = stiff.find(WORLD)
        self._body = {
            name: (WORLD if stiff.find(name) == world else stiff.find(name)) for name in found
        }
        # what moves together: tied by a joint, a motion link, or one inside the other
        near = _Groups()
        by_name = {link.Name: link for link in links}
        for link in links:
            a, b = self._body[joints.part1(link).Name], self._body[joints.part2(link).Name]
            if WORLD not in (a, b):
                near.join("p:" + a, "p:" + b)
        for link in links:
            for p in (joints.part1(link), joints.part2(link)):
                if self._body[p.Name] != WORLD:
                    near.join("j:" + link.Name, "p:" + self._body[p.Name])
        for tie in ties:
            if tie.Joint1.Name in by_name and tie.Joint2.Name in by_name:
                near.join("j:" + tie.Joint1.Name, "j:" + tie.Joint2.Name)
        for name, p in found.items():
            for outer in joints.ancestors(p):
                if outer.Name in found and WORLD not in (
                    self._body[name],
                    self._body[outer.Name],
                ):
                    near.join("p:" + self._body[name], "p:" + self._body[outer.Name])
        self.body = self._body[part.Name]
        mine = near.find("p:" + self.body)
        self.joints = [
            link
            for link in links
            if not _is_rigid(link) and near.find("j:" + link.Name) == mine
        ]
        self.parts = {}  # name -> (part, its body, its place seen from the body)
        poses = {WORLD: np.eye(4)}
        for name, p in found.items():
            body = self._body[name]
            if body == WORLD or near.find("p:" + body) != mine:
                continue
            place = to_matrix(joints.global_placement(p))
            if body not in poses:
                poses[body] = place
            self.parts[name] = (p, body, core.inverse(poses[body]) @ place)
        made = []
        self.has_locks = False
        for link in self.joints:
            a, b = self._body[joints.part1(link).Name], self._body[joints.part2(link).Name]
            if a == b:
                continue
            lim = joints.limits(link)
            locked = joints.is_locked(link)
            self.has_locks = self.has_locks or locked
            made.append(
                core.Joint(
                    link.Name,
                    joints.fusion_type(link),
                    a,
                    b,
                    core.inverse(poses[a]) @ to_matrix(joints.jcs_global(link, 0)),
                    core.inverse(poses[b]) @ to_matrix(joints.jcs_global(link, 1)),
                    joints.slide_axis(link),
                    {k: (lim[k]["min"], lim[k]["max"]) for k in joints.motions_of(link)},
                    joints.value(link)[0],
                    locked,
                )
            )
        names = {j.name for j in made}
        tied = []
        for tie in ties:
            if tie.Joint1.Name not in names or tie.Joint2.Name not in names:
                continue
            data = joints.link_data(tie)
            first = data["motion1"] or joints.default_motion(tie.Joint1)
            second = data["motion2"] or joints.default_motion(tie.Joint2)
            if tie.Joint1 is tie.Joint2 and first == second:
                continue
            ratio = joints.motion_core.link_ratio(data["value1"], data["value2"], data["reverse"])
            tied.append(
                core.Link(tie.Joint1.Name, first, tie.Joint2.Name, second, ratio, data["offset"])
            )
        # (a body nothing chains to the ground is left out: only its nesting brought it here)
        self.core = core.Mechanism(poses, WORLD, made, tied)
        self.start_angles = {
            j.Name: joints.value(j)[0] for j in self.joints if joints.has_angle(j)
        }

    # -- what it is ----------------------------------------------------------------------------
    def whole(self):
        """True when a drag of the part needs the whole mechanism: it hangs on several joints,
        or on a closed loop, or a joint is locked."""
        mech = self.core
        if self.body == WORLD or self.body not in mech.index or not mech.closed:
            return False
        if mech.closing or self.has_locks:
            return True
        twist = mech.pose_twist(self.body)
        carrying = {
            j.name
            for j in mech.tree
            if abs(twist[:, j.first : j.first + j.count]).max(initial=0.0) > 0.0
        }
        return len(carrying) > 1

    def held(self):
        return self.body == WORLD or self.core.freedoms(self.body) == 0

    def place_of(self, name, poses):
        """Where a part stands (App.Placement, design coordinates) for {body: pose}."""
        _part, body, seen = self.parts[name]
        return from_matrix(poses[body] @ seen) if body in poses else None

    # -- moving --------------------------------------------------------------------------------
    def write(self):
        """Put the document's parts where the mechanism stands (parents first: a component
        inside another one is placed in its frame)."""
        poses = self.core.poses()
        for name, (part, _body, _seen) in sorted(
            self.parts.items(), key=lambda item: joints._depth(item[1][0])
        ):
            there = self.place_of(name, poses)
            if there is not None and not joints.same_place(
                joints.global_placement(part), there, 1e-11
            ):
                joints.set_global_placement(part, there)
        self.count_turns(90.0)

    def count_turns(self, far=1e-9):
        """The joints remember the angle they came to, whole turns included (on the way only
        those `far` degrees from the one they remember: nearer, joints.value reads right)."""
        for joint in self.joints:
            was = self.start_angles.get(joint.Name)
            if was is None or joint.Name not in self.core.joints:
                continue
            now = float(self.core.value(joint.Name, "angle"))
            if abs(now - was) > far:
                self.start_angles[joint.Name] = now
                joints.store_angle(joint, now)
