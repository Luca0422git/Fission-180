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

import time

import FreeCAD as App

from . import joints, joints_reach, tangent, warn
from .i18n import tr

try:
    import numpy as np

    from . import mechanism_core as core
except Exception as _exc:  # pragma: no cover (numpy comes with every FreeCAD build)
    np = core = None
    warn("mechanisms are dragged one joint at a time: %s" % _exc)

WORLD = ""  # the fixed body's name
AGAIN = 4  # times at most a move that came up against a part goes on from there (Mechanism.go)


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
    """The mechanism `part` is in. `held`: joints that keep the value they have. `loose`: the
    tangent relationships are not kept but listed (`touching`), to be closed (settle). `still`:
    a component that stays where it is, as if it were grounded. `push`: with contact sets on
    the parts push each other (contact.Bumpers), and a joint with a Rest value has a spring.
    `open_`: joints that do not hold yet: what only they hold is put to them, those that close a
    loop are listed (`apart`), to be brought together (mend).
    `without`: joints left out, as if they were suppressed (rivals). `flipped`: joints taken as
    if Flip were pressed in their dialog."""

    def __init__(
        self, part, held=(), loose=False, still=None, push=False, open_=(), without=(), flipped=()
    ):
        if core is None:
            raise joints.JointError(tr("numpy is missing: no whole mechanism can be moved."))
        doc = part.Document
        self.doc = doc
        self.part = part
        links = [x for x in _links(doc) if not any(x is o for o in without)]
        ties = _motion_links(doc)
        self.tangents = tangent.active(doc)
        sides = {t.Name: (tangent.part(t, 0), tangent.part(t, 1)) for t in self.tangents}
        found = {}
        for link in links:
            for p in (joints.part1(link), joints.part2(link)):
                found[p.Name] = p
        for pair in sides.values():
            for p in pair:
                found.setdefault(p.Name, p)
        found.setdefault(part.Name, part)
        grounded = {
            g.ObjectToGround.Name for g in joints.grounds(doc) if g.ObjectToGround is not None
        }
        if still is not None:
            grounded.add(still.Name)
        # one body: what rigid joints hold together; what is held to the ground is the ground
        stiff = _Groups()
        for name in grounded & set(found):
            stiff.join(name, WORLD)
        rigid = [x for x in links if _is_rigid(x) and not any(x is o for o in open_)]
        for link in rigid:
            stiff.join(joints.part1(link).Name, joints.part2(link).Name)
        # what hangs on nothing but the component it sits in goes where that goes (a bolt with its
        # nut in a linkage's rocker stayed behind when the crank turned)
        taken = {part.Name} | {p.Name for pair in sides.values() for p in pair}
        if still is not None:
            taken.add(still.Name)
        for home, anchor, members in joints.riders(doc):
            if not taken & {m.Name for m in members}:
                outer = [home] + joints.ancestors(home)
                outer = next((o for o in outer if o.Name in found), None)
                if outer is not None:
                    stiff.join(anchor.Name, outer.Name)
        world = stiff.find(WORLD)
        self._body = {
            name: (WORLD if stiff.find(name) == world else stiff.find(name)) for name in found
        }
        # what moves together: tied by a joint, a motion link, a tangent relationship, or one
        # inside the other
        near, chains = _Groups(), _Groups()
        by_name = {link.Name: link for link in links}
        snapped = set()
        links.sort(key=lambda link: any(link is o for o in open_))
        for link in links:
            bodies_ = [self._body[p.Name] for p in (joints.part1(link), joints.part2(link))]
            if not any(link is o for o in open_):
                chains.join(*bodies_)
            elif chains.find(bodies_[0]) != chains.find(bodies_[1]):
                # nothing else holds the two to each other: they are simply put together there
                chains.join(*bodies_)
                snapped.add(link.Name)
            for body in bodies_:
                if body != WORLD:
                    near.join("j:" + link.Name, "p:" + body)
        for tie in ties:
            if tie.Joint1.Name in by_name and tie.Joint2.Name in by_name:
                near.join("j:" + tie.Joint1.Name, "j:" + tie.Joint2.Name)
        for name, pair in sides.items():
            for p in pair:
                if self._body[p.Name] != WORLD:
                    near.join("t:" + name, "p:" + self._body[p.Name])
        pairs = self._bumping(doc, found) if push else []
        for a, b in pairs:
            names = [n for n in (a.Name, b.Name) if self._body.get(n, WORLD) != WORLD]
            for name in names[1:]:
                near.join("p:" + self._body[names[0]], "p:" + self._body[name])
        for name, p in found.items():
            for outer in joints.ancestors(p):
                if outer.Name in found and WORLD not in (
                    self._body[name],
                    self._body[outer.Name],
                ):
                    near.join("p:" + self._body[name], "p:" + self._body[outer.Name])
        self.body = self._body[part.Name]
        mine = near.find("p:" + self.body)
        names = {link.Name for link in rigid}
        self.joints = [
            link for link in links if link.Name not in names and near.find("j:" + link.Name) == mine
        ]
        self.tangents = [t for t in self.tangents if near.find("t:" + t.Name) == mine]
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
        made = self._anchors(chains, found, poses)
        self.apart = []
        self.has_locks = False
        names_held = {j.Name for j in held if j is not None}
        for link in self.joints:
            a, b = self._body[joints.part1(link).Name], self._body[joints.part2(link).Name]
            if a == b:
                continue
            turned = np.diag([1.0, -1.0, -1.0, 1.0] if link in flipped else [1.0] * 4)
            lim = joints.limits(link)
            locked = joints.is_locked(link)
            self.has_locks = self.has_locks or locked
            is_open = any(link is o for o in open_) and link.Name not in snapped
            (self.apart if is_open else made).append(
                core.Joint(
                    link.Name,
                    joints.fusion_type(link),
                    a,
                    b,
                    core.inverse(poses[a]) @ to_matrix(joints.jcs_global(link, 0)) @ turned,
                    core.inverse(poses[b]) @ to_matrix(joints.jcs_global(link, 1)),
                    joints.slide_axis(link),
                    {k: (lim[k]["min"], lim[k]["max"]) for k in joints.motions_of(link)},
                    joints.value(link)[0],
                    locked or link.Name in names_held,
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
        self.touching = [self._touching(t, *sides[t.Name]) for t in self.tangents]
        self.watch = None  # contact.Watcher: the pairs of parts minded, and those that cannot be
        self.bumpers = self._bumpers(pairs)
        self.core = core.Mechanism(
            poses,
            WORLD,
            made,
            tied,
            contacts=() if loose else self.touching,
            bumpers=self.bumpers,
            springs=self._springs() if self.bumpers else None,
        )
        if self.bumpers:
            self.core.drawn_by(self.body)
            self.bumpers.look(self.core.poses())
        self.start_angles = {j.Name: joints.value(j)[0] for j in self.joints if joints.has_angle(j)}

    def _bumping(self, doc, found):
        """The pairs of parts contact sets keep apart, of which a joint moves at least one."""
        from . import contact

        moving = {n: b for n, b in self._body.items() if b != WORLD and n in found}
        return contact.pairs_between(doc, moving)

    def _bumpers(self, pairs):
        from . import contact

        mine = [(a, b) for a, b in pairs if a.Name in self.parts or b.Name in self.parts]
        if not mine:
            return None
        still = {
            p.Name: joints.global_placement(p)
            for pair in mine
            for p in pair
            if p.Name not in self.parts
        }

        def places(poses):
            if known and known[0] is poses:  # (asked several times on each step)
                return known[1]
            out = dict(still)
            out.update((name, self.place_of(name, poses)) for name in moving)
            known[:] = [poses, out]
            return out

        def body_of(name):
            return self.parts[name][1] if name in self.parts else WORLD

        watch = contact.Watcher(mine)
        known = []
        moving = {p.Name for pair in watch.pairs for p in pair} - set(still)
        self.watch = watch
        return contact.Bumpers(watch, places, body_of, self._plane_axis()) if watch else None

    def _plane_axis(self):
        """The axis of the plane every joint moves its component in, or None."""
        axis = None
        slides = []
        for joint in self.joints:
            kind = joints.fusion_type(joint)
            z = joints.jcs_global(joint, 1).Rotation.multVec(App.Vector(0, 0, 1))
            if kind == "slider":
                slides.append(z)
            elif kind in ("revolute", "planar", "pinslot"):
                if axis is not None and abs(abs(axis.dot(z)) - 1.0) > 1e-9:
                    return None
                axis = axis or z
            else:
                return None
        if axis is None:  # (only slides: across two of them, or any way across one)
            if not slides:
                return None
            for other in slides[1:]:
                across = slides[0].cross(other)
                if across.Length > 1e-6:
                    axis = across.normalize()
            if axis is None:
                side = App.Vector(0, 0, 1) if abs(slides[0].z) < 0.9 else App.Vector(1, 0, 0)
                axis = (side - slides[0] * side.dot(slides[0])).normalize()
        return axis if all(abs(axis.dot(z)) < 1e-9 for z in slides) else None

    def _springs(self):
        """{(joint name, motion): value} of the joints that go back to their Rest."""
        out = {}
        for joint in self.joints:
            lim = joints.limits(joint)
            for motion in joints.motions_of(joint):
                if lim[motion]["rest"] is not None and not joints.is_locked(joint):
                    out[(joint.Name, motion)] = lim[motion]["rest"]
        return out

    def _anchors(self, chains, found, poses):
        """What stands in for a joint to the ground: a chain of bodies no joint holds to the
        ground hangs on the part joints.anchor_of names, which stays where it is; the dragged
        part itself, when it is that one, goes anywhere."""
        made, done = [], {chains.find(WORLD)}
        for name, (p, body, _seen) in self.parts.items():
            chain = chains.find(body)
            if chain in done:
                continue
            done.add(chain)
            anchor = joints.anchor_of(p)
            root = self._body.get((anchor or p).Name, body)
            if root not in poses or root == WORLD:
                root = body
            kind = "float" if root == self.body else "rigid"
            made.append(core.Joint("(hold %s)" % root, kind, root, WORLD, np.eye(4), poses[root]))  # no-tr
        return made

    def _touching(self, relation, one, other):
        """The contact of a tangent relationship as mechanism_core asks for it."""
        touch = tangent.touch(relation)
        a, b = self._body[one.Name], self._body[other.Name]
        seen = {}
        for p in (one, other):
            known = self.parts.get(p.Name)
            # (a part of the fixed body is not in self.parts: it stands where it is)
            seen[p.Name] = known[2] if known else to_matrix(joints.global_placement(p))

        def contact(poses):
            fa, fb = poses[a] @ seen[one.Name], poses[b] @ seen[other.Name]
            gap, point, normal = touch.gap(core.inverse(fa) @ fb)
            return [(gap, a, b, fa[:3, :3] @ point + fa[:3, 3], fa[:3, :3] @ normal)]

        contact.touch = touch
        return contact

    # -- what it is ----------------------------------------------------------------------------
    def one_body(self, joint):
        """True when rigid joints, rigid groups or the ground hold the two components of `joint` to
        each other."""
        one, other = (self._body.get(p.Name) for p in (joints.part1(joint), joints.part2(joint)))
        return one is not None and one == other

    def whole(self):
        """True when a drag of the part needs the whole mechanism: it hangs on several joints,
        or on a closed loop, or a joint is locked."""
        mech = self.core
        if self.body == WORLD or self.body not in mech.index or not mech.closed:
            return False
        if mech.closing or self.has_locks or self.tangents or self.bumpers:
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
    def bodies(self):
        """{part name: its rigid body} of the parts that can move (contact.pairs_between)."""
        return {name: body for name, (_p, body, _seen) in self.parts.items()}

    def go(self, goal, watch=None, slice=None):
        """mechanism_core's go, stopped where the parts `watch` (contact.Watcher) minds run into
        each other. Returns the pair that touches there, or None. `slice`: contact.NotYet comes after
        so many seconds of reading the parts (a big design): nothing has moved then; ask again."""
        if self.bumpers:
            from . import contact

            self.bumpers.begin(slice)
            later = self.watch.later
            then = (self.core.remember(), self.bumpers.remember()) if later else None
            try:
                for _ in range(AGAIN):
                    stood = self.core.state.q
                    if later:  # (there first, then what may touch is looked at closely)
                        self._roughly(goal)
                    answer = self.core.go(goal, stride=self.bumpers.stride, whole=30 if later else None)
                    # (it came up against a part: what a pointer that goes there step by step would push
                    # is pushed too when it is there at once, or was not followed for a while)
                    if answer == "there" or not self.core.pressed:
                        break
                    if float(abs(self.core.state.q - stood).max(initial=0.0)) <= 1e-6 * self.core.size:
                        break
            except contact.NotYet:
                self.core.go_back(then[0])  # (asked again it goes the same way)
                self.bumpers.go_back(then[1])
                raise
            return self.core.pressed[0] if answer != "there" and self.core.pressed else None
        touched = []

        def free(poses):
            pair = watch.blocked({name: self.place_of(name, poses) for name in self.parts})
            if pair is not None:
                touched[:] = [pair]
            return pair is None

        answer = self.core.go(
            goal, free if watch else None, stride=max(0.4 * watch.thin, 0.05) if watch else None
        )
        return touched[0] if answer == "blocked" and touched else None

    def _roughly(self, goal):
        """go in a big design, looking less often at parts that hardly move against each other; where
        that ends they are looked at closely, and it was for nothing if they cannot be there."""
        sure = self.core.state
        self.bumpers.rough, stuck = True, self.core.stuck
        try:
            self.core.go(goal, stride=self.bumpers.stride, whole=60)
            self.bumpers.rough = False
            if not self.core.settle_apart():
                self.core.state = sure
        finally:
            self.bumpers.rough, self.core.stuck = False, stuck

    def let_go(self):
        """Nothing pulls any more: the joints with a Rest value go back to it, pushing what is in
        their way, as far as the parts let them."""
        self.core.let_go()
        self.bumpers.begin()
        for _ in range(40):
            before = self.core.state.q.copy()
            self.core.go(self.core.nothing(), stride=self.bumpers.stride)
            if float(np.abs(self.core.state.q - before).max()) < 1e-4:
                break
        self.write()
        self.count_turns()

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


# -- driving a joint of a mechanism ----------------------------------------------------------------
class Path:
    """A joint driven again and again (Drive Joints, an animation) where tangent faces have to
    stay together: go(angle, slide) as joints_reach.LoopPath's."""

    def __init__(self, joint, pairs=()):
        from . import contact

        part, _side = joints.driven_part(joint)
        self.joint = joint
        self.hit = None
        self.mech = Mechanism(part, push=pairs is None)
        self.watch = contact.Watcher(pairs or ())

    def go(self, angle=None, slide=None):
        return self.go_all([(self.joint, angle, slide)])

    def go_all(self, targets):
        """[(joint, angle or None, slide or None)], within their limits. Returns the first
        joint's (angle, slide) then. contact.CalledOff: Cancel was pressed, and nothing moved."""
        wanted = []
        for joint, angle, slide in targets:
            for motion, asked in (("angle", angle), ("slide", slide)):
                if asked is not None and joint.Name in self.mech.core.joints:
                    wanted.append((joint.Name, motion, asked))
        self.hit = None
        if wanted:
            from . import contact_progress

            goal = self.mech.core.at_values(wanted)
            with contact_progress.moving(self.mech.watch) as going:
                self.hit = self.mech.go(goal, self.watch, slice=going.slice)
            self.mech.write()
            self.mech.count_turns()
        return joints.value(targets[0][0])


def path_for(joint, pairs=()):
    """A Path when the joint's mechanism has a closed loop, faces that must stay tangent or a
    locked joint, else None. `pairs`: contact pairs that stop it (None: the design's
    own contact sets)."""
    doc = joint.Document
    pushing = pairs is None and joints.contact_mode(doc) != "off"  # (then parts push)
    if core is None or not (
        pushing
        or tangent.tangents(doc)
        or any(joints.is_locked(j) for j in joints.joints(doc))
        or joints_reach.loops(joint)
    ):
        return None
    try:
        path = Path(joint, pairs)
        mech = path.mech
        needed = mech.tangents or mech.has_locks or mech.bumpers or mech.core.closing
        return path if needed and mech.core.closed else None
    except joints.JointError:
        raise
    except Exception as exc:
        warn("%s: %s" % (joint.Label, exc))
        return None


MEND_TIME = 3.0  # s after which mend starts from no other place any more (but one)


def mend(doc, tries=8, held=()):
    """The joints FreeCAD's solver could not satisfy (joints.broken_joints), brought together step
    by step while all the others hold: the last joint of a linkage whose parts lay anywhere. From
    where the parts stand first, then from other places the mechanism can stand in (it can be
    folded the wrong way). `held`: joints that keep their value. True when every joint holds then;
    else nothing moved: False when they cannot hold, None when that is not sure."""
    start = joints.placements(doc)
    left = _torn(doc)
    if core is None or not left:
        return None
    until = time.monotonic() + MEND_TIME
    held = [j for j in held if j is not None and not any(j is x for x in left)]
    sure = True
    try:
        for joint in left:
            if joints.satisfied(joint):
                continue
            tied = _tied(doc, joint)
            sure = sure and tied
            if tied and _beside(doc, left):  # (soon known, however much hangs on it)
                ring, miss = _joined(joint, left, tries, alone=True)
                if ring is not None and miss > 1e-6:
                    break
            mech, miss = _joined(joint, left, tries, held=held, until=until)
            if mech is None:
                sure = False
                break
            mech.write()
            if miss > 1e-6:
                break
        if not _torn(doc):
            return True
    except Exception as exc:
        warn("joints: %s" % exc)
        sure = False
    joints.apply_placements(doc, start)
    return False if sure else None


def _torn(doc):
    """The joints (and what holds the members of a rigid group) that do not hold where the
    parts stand; a Pin-Slot for its slot."""
    links, out = _links(doc), []
    for link in joints.active_links(doc):
        if not joints.satisfied(link):
            mine = getattr(link, joints.PROPS["parent"], None) if _is_slot_helper(link) else link
            if any(mine is x for x in links) and not any(mine is x for x in out):
                out.append(mine)
    return out


def _named(links):
    """The joints and rigid groups a person knows these links as, each once."""
    out = []
    for link in links:
        known = getattr(link, joints.PROPS["parent"], None) if joints.is_helper(link) else link
        if known is not None and not any(known is x for x in out):
            out.append(known)
    return out


def _spot(part):
    return WORLD if joints.is_grounded(part) else part.Name


def _edges(links):
    if not links:
        return []
    ground = {g.ObjectToGround.Name for g in joints.grounds(links[0].Document) if g.ObjectToGround}
    out = []
    for x in links:
        ends = (joints.part1(x).Name, joints.part2(x).Name)
        out.append((x.Name, *(WORLD if n in ground else n for n in ends)))
    return out


def _tied(doc, joint):
    """Whether other joints hold the two components of `joint` to each other as well."""
    ends = _spot(joints.part1(joint)), _spot(joints.part2(joint))
    others = [x for x in _links(doc) if x is not joint]
    return ends[0] == ends[1] or bool(joints.core.between(_edges(others), *ends))


def _beside(doc, left, without=()):
    """The links that do not hold the components of any of `left` to each other."""
    links = [x for x in _links(doc) if not any(x is o for o in without)]
    needed = {x.Name for x in left}
    for joint in left:
        ends = _spot(joints.part1(joint)), _spot(joints.part2(joint))
        if ends[0] != ends[1]:
            needed.update(joints.core.between(_edges([x for x in links if x is not joint]), *ends))
    return [x for x in links if x.Name not in needed]


def _joined(joint, left, tries, without=(), held=(), until=None, flipped=(), alone=False):
    """(the mechanism of `joint` with the joints `left` brought together as near as they come,
    how far that is off as a share of its size), or (None, inf). Nothing in the design moves.
    `alone`: only with the joints that hold the components of `left` to each other: what hangs
    on them has no say in whether it can hold."""
    none = (None, float("inf"))
    part = next(
        (p for p in (joints.part1(joint), joints.part2(joint)) if not joints.is_grounded(p)), None
    )
    if part is None:
        return none
    if alone:
        without = [*without, *_beside(joint.Document, left, without)]
    mech = Mechanism(part, held=held, open_=left, without=without, flipped=flipped)
    if mech.one_body(joint):  # (rigid joints hold its two components to each other in another place)
        return mech, float("inf")
    mine = [j for j in mech.apart if j.a in mech.core.index and j.b in mech.core.index]
    if not mech.core.closed or len(mine) < len(mech.apart):
        return none
    if not mine:
        return (mech, 0.0) if joint.Name in mech.core.joints else none
    goal, best, began = mech.core.joining(mine), None, mech.core.state
    if mech.core.n == 0:  # nothing of it can move: what does not hold where it stands cannot hold
        if not all(_solver_holds(j) for j in held):
            return none
        return mech, float(np.abs(goal(began)[0]).max()) / mech.core.size
    for attempt in range(tries):
        if attempt > 1 and until is not None and time.monotonic() > until:
            break
        mech.core.state = began
        there = began if attempt == 0 else mech.core.shaken(attempt)
        if there is None:
            continue
        mech.core.state = there
        mech.core.tangent, mech.core.damping = None, 1e-3
        mech.core.go(goal, most=300)
        miss = float(np.abs(goal(mech.core.state)[0]).max()) / mech.core.size
        if best is None or miss < best[0]:
            best = (miss, mech.core.state)
        if miss < 1e-6:
            break
    mech.core.state = best[1]
    return mech, best[0]


def _solver_holds(joint):
    """Whether FreeCAD's solver keeps this joint at its value too (joints._holding): it would turn
    another one back instead, and find a place where ours says there is none."""
    return joints.is_locked(joint) or (joint.JointType in joints.HOLDABLE and joints.in_loop(joint))


def stiff(joint):
    """True when the two components of `joint` are one body (one_body) and every joint holds where
    the parts stand: it cannot go anywhere."""
    if core is None or joints.broken_joints(joint.Document):
        return False
    return Mechanism(joints.part1(joint)).one_body(joint)


RIVAL_TIME = 1.5  # s that looking for the joints that fight may take


def _has_flip(joint):
    """Whether its dialog has a Flip (an as-built joint has none)."""
    snaps = [joints._json(joint, joints.PROPS[key], {}) or {} for key in ("snap1", "snap2")]
    return joints.is_joint(joint) and not any(s.get("kind") == "asbuilt" for s in snaps)


def fight(doc):
    """(the joints and rigid groups that do not hold where the parts stand, their rivals, whether
    Flip in the joint's dialog would make them hold)."""
    torn = _torn(doc)
    names = _named(torn)
    against = _named(rivals(doc, torn))
    flip = False
    if len(torn) == 1 and _has_flip(torn[0]):
        flip = _joined(torn[0], torn, 3, flipped=torn, alone=True)[1] < 1e-6
    return names, [x for x in against if not any(x is n for n in names)], flip


def rivals(doc, broken):
    """The links that `broken` ones cannot hold together with: each of which, left out, lets the
    rest hold. When no single one does (or there is no time to try them all), those that hold the
    two components of the first broken joint to each other the shortest way."""
    if core is None or not broken:
        return []
    first = broken[0]
    links = [x for x in _links(doc) if not any(x is b for b in broken)]

    edges = _edges(links)
    ends = _spot(joints.part1(first)), _spot(joints.part2(first))
    if ends[0] == ends[1]:
        return []
    ring = set(joints.core.between(edges, *ends))
    found, until = [], time.monotonic() + RIVAL_TIME
    for link in links:
        if link.Name not in ring:
            continue
        if len(broken) == 1 and not joints.core.between(
            [e for e in edges if e[0] != link.Name], *ends
        ):
            found.append(link)  # (nothing else holds them to each other)
        elif time.monotonic() < until:
            if _joined(first, broken, 3, without=(link,), alone=True)[1] < 1e-6:
                found.append(link)
    if found:
        return found
    way = _shortest(edges, *ends)
    return [x for x in links if x.Name in way]


def _shortest(edges, start, end):
    """The names of the edges [(name, a, b)] of the shortest way from start to end."""
    came, now = {start: None}, [start]
    while now and end not in came:
        ahead = []
        for spot in now:
            for name, a, b in edges:
                for here, there in ((a, b), (b, a)):
                    if here == spot and there not in came:
                        came[there] = (name, spot)
                        ahead.append(there)
        now = ahead
    out, spot = set(), end
    while came.get(spot):
        name, spot = came[spot]
        out.add(name)
    return out


def settle(doc, held=(), moving=None, still=None):
    """Bring the faces of every tangent relationship together again after something moved
    (`held`: joints that keep their value; `moving`: the free component that may go anywhere;
    `still`: a component that stays where it is). Returns 0, or -2 with joints'
    message about what cannot hold.
    """
    apart = tangent.broken(doc)
    if not apart:
        return 0
    done = set()
    for relation in apart:
        if relation.Name in done:
            continue
        part = moving
        if part is None:
            part = next(
                (
                    p
                    for p in (tangent.part(relation, 0), tangent.part(relation, 1))
                    if not joints.is_grounded(p) and p is not still
                ),
                None,
            )
        if part is None:
            break
        mech = Mechanism(part, held=held, loose=True, still=still)
        done.update(t.Name for t in mech.tangents)
        mech.core.go(mech.core.closing_up(mech.touching))
        mech.write()
        mech.count_turns()
    left = tangent.broken(doc)
    if left:
        joints.say_broken([t.Label for t in left])
        return -2
    return 0
