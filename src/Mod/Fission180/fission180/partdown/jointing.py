# SPDX-License-Identifier: LGPL-2.1-or-later
"""The joints of an imported Partdown assembly, as Fission's own joints (no Qt).

Every part stands in its place already (placing.py); a joint is made where the two frames of the file are, and its
origins follow the geometry or the formulas that the frames stand on. A joint to the world or to a frame of the
assembly stands on a grounded component with a small plane at that frame; a fixed one just grounds the part."""

import math

import FreeCAD as App

from .. import log
from . import build, placing, values
from ..i18n import tr

KINDS = {"fixed": "rigid", "revolute": "revolute", "prismatic": "slider", "cylindrical": "cylindrical", "ball": "ball",
         "planar": "planar", "pin_slot": "pinslot"}  # fmt: skip
MARK = 10.0  # mm: how large the plane at a frame of the assembly is drawn
NEAR = 1e-6


class Joints:
    """The part of design.Design that makes the joints."""

    def _joints(self, assembly, only=None):
        """The joints of an assembly; only: these of them, by id (an update: what is grounded stays as it is)."""
        from .. import joints

        path = self._path_of(assembly["id"])
        if path is None or not assembly["uses"]:
            return
        ends = placing.Ends(assembly, self.things, self._built_frame)
        held = any("use" not in end for j in assembly["joints"] for end in (j["a"], j["b"]))
        first = self.used.get(path + assembly["uses"][0]["id"])
        if not path and not held and first is not None and only is None:
            joints.ground(first)
        every = [j for j in assembly["joints"] if not j.get("off") and not j.get("cannot")]
        going = [j for j in every if only is None or j["id"] in only]
        closing = [j for j in going if j.get("close")]
        for joint in [j for j in going if not j.get("close")] + closing:
            self._say(tr("Joint: {name}", name=joint["title"]))
            self._tried(joint, lambda: self._joint(joint, ends, path, assembly))
        if closing:
            self._tried(closing[-1], lambda: self._close(every, path))
        for joint in every:  # (one that follows a joint that was made anew follows the new one)
            leader = (joint.get("follows") or "").partition(".")[0]
            if joint in going and (leader or joint.get("pitch")) or leader in [j["id"] for j in going]:
                self._tried(joint, lambda: self._linked(joint, assembly, path))

    def _tried(self, joint, make):
        try:
            make()
        except Exception as exc:
            if joint not in self.unjoined:
                self.unjoined.append(joint)
            self.finding(joint, tr("the joint was not made: {error}", error=str(exc)))

    def _joint_there(self, joint, path):
        """The joint of a line, made now or before (an update), or None."""
        made = self.joints.get(path + joint["id"])
        return made if made is not None else self._marked(joint["key"])

    def _marked(self, key):
        return next((o for has, o in self.ours() if has == key), None)

    def _path_of(self, name):
        """"" for the main assembly, "hand." for one whose original is the use `hand`; None when nowhere."""
        if name == self.main["id"]:
            return ""
        home = self.homes.get(name)
        return next((path + "." for path, part in self.used.items() if part is home and home is not None), None)

    # -- one joint

    def _joint(self, joint, ends, path, assembly):
        from .. import joints

        kind = KINDS.get(joint["kind"])
        if kind is None:
            raise build.Cannot(tr("Fission has no joint that keeps two axes parallel and lets a part slide every way."))
        if joint["kind"] == "fixed" and self._just_grounded(joint, ends, path):
            return
        sides = {word: self._side(joint, word, ends, path, assembly) for word in ("a", "b")}
        if kind == "rigid" and not any(side["moves"] for side in sides.values()):
            made = joints.create_as_built_joint(self.doc, kind, sides["b"]["part"], sides["a"]["part"])
        else:
            picks = self._picked(sides["b"], joint, "moving") + self._picked(sides["a"], joint, "standing")
            made = joints.create_joint(self.doc, kind, *picks)
            joints.set_offset(made, mate=not joint["same_way"], **sides["a"].get("away", {}))
            joints.refresh_placements(made)  # (the solver reads these: or its first move turns the part around)
            self._limits(made, joint, alone=True)
        made.Label = joint["title"]
        if joint.get("note"):
            made.Label2 = joint["note"]
        build.mark(made, joint["key"])
        self.joints[path + joint["id"]] = made

    def _just_grounded(self, joint, ends, path):
        """fixed(world, a part's frame): the part is grounded, unless a formula moves its frame. (In an assembly that
        another one uses nothing is grounded: its parts go where that puts them.)"""
        from .. import joints

        loose = [end for end in (joint["a"], joint["b"]) if "use" in end]
        if len(loose) != 1 or path:
            return False
        part = self._part_of(loose[0], path)
        if part is None or self._moves(self._origin_nums(loose[0], path)) or self._follows_shape(loose[0], path):
            return False
        made = joints.ground(part)
        made.Label = joint["title"]
        build.mark(made, joint["key"])
        self.joints[path + joint["id"]] = made
        return True

    @staticmethod
    def _moves(nums):
        return nums is not None and any(text for _value, text in nums)

    def _part_of(self, end, path):
        return self.used.get(path + ".".join([end["use"]] + end.get("path", [])))

    def _side(self, joint, word, ends, path, assembly):
        """{"part", "frame" (its matrix there), "nums" (its origin with formulas or None), "pick" (geometry it follows)}"""
        end, off = joint[word], "offset_" + word
        frame = self._own_frame(end, ends, path)
        if frame is None:
            raise build.Cannot(tr("its place follows from a face."))
        if "use" not in end:
            return {"part": self._standing_frame(end, frame, path, assembly), "frame": self._with_offset(joint, word, frame),
                    "nums": None, "pick": None, "moves": False}  # fmt: skip
        part = self._part_of(end, path)
        if part is None:
            raise build.Cannot(tr("one of its parts is not there."))
        nums, pick = self._origin_nums(end, path), None
        away = self._beside(joint, word)
        if nums is None and self._follows_shape(end, path):
            pick = None if away is None else self._on_the_rim(part, frame)
            if pick is None:
                self.finding(joint, tr("The place of {name} in {part} follows from a face. When a parameter moves that face, this joint"
                                    " does not go along.", name=end["frame"], part=part.Label), "note")  # fmt: skip
        if off in joint and nums is not None:
            away = placement(frame).Rotation.multVec(placement(placing.offset(joint, word)).Base)
            nums = [(value + far, "%s + %s mm" % (text, values.digits(far)) if text and abs(far) > 1e-9 else text)
                    for (value, text), far in zip(nums, away)]  # fmt: skip
        frame = self._with_offset(joint, word, frame)
        return {"part": part, "frame": frame, "nums": nums, "pick": pick, "moves": pick is not None or self._moves(nums),
                "away": away if pick is not None else {}}  # fmt: skip

    @staticmethod
    def _beside(joint, word):
        """offset_a as the offsets of a Fission joint, {} without one; None when they cannot say it."""
        if "offset_" + word not in joint:
            return {}
        found = placing.offset(joint, word)
        if word == "b" or found is None or found[2][2] < 1.0 - 1e-12:
            return None
        return {"x": found[0][3], "y": found[1][3], "z": found[2][3], "angle": math.degrees(math.atan2(found[1][0], found[0][0]))}

    @staticmethod
    def _with_offset(joint, word, frame):
        found = placing.offset(joint, word)
        if found is None:
            raise build.Cannot(tr("the file does not say which way the x of its offset_{side} points.", side=word))
        return placing.joined(frame, found)

    def _picked(self, side, joint, word):
        """[pick, snap] of one side: on the edge that the frame follows, or on a joint origin of its own."""
        from .. import joints

        if side["pick"] is not None:
            return list(side["pick"])
        origin = self._joint_origin(side["part"], side["frame"], side["nums"], joint, word)
        pick = joints.Pick(side["part"], origin, "")
        return [pick, joints.snap_candidates(pick)[0]]

    # -- what a side stands on

    def _step_of(self, end, path):
        """(the frame's step, the thing it is in, the last use on the way) of an end that names a use."""
        thing, use = self.things[self.main["id"]] if not path else None, None
        for name, home in self.homes.items():
            if path and home is self.used.get(path[:-1]):
                thing = self.things[name]
        for word in [end["use"]] + end.get("path", []):
            use = next((u for u in (thing or {}).get("uses", []) if u["id"] == word), None)
            if use is None:
                return None, None, None
            thing = self.things[use.get("part") or use.get("assembly")]
        step = next((s for s in thing.get("steps", []) if s["id"] == end["frame"]), None)
        if step is not None and end.get("nth") is not None:
            step = dict(step, nth=end["nth"])
        return step, thing, use

    def _own_frame(self, end, ends, path):
        """The matrix of an end's frame in the component that it belongs to (hand.palm.rail: in the palm), or None."""
        _use, frame = ends.frame(end)
        if frame is None or not end.get("path"):
            return frame
        _step, thing, use = self._step_of(end, path)
        return ends.named(thing, end["frame"], use["mirror"], end.get("nth"))

    def _origin_nums(self, end, path):
        """The origin of an end's frame as numbers with their formulas (Fission's names), or None."""
        step, thing, use = self._step_of(end, path)
        nums = placing.origin_nums(step, thing) if step is not None else None
        if nums is None:
            return None
        flip = placing.MIRRORS.get(use["mirror"])
        out = []
        for k, num in enumerate(nums):
            value, text = values.number(num), self.names[thing["id"]].text(num, "mm")
            if k == flip:
                value, text = -value, "-(%s)" % text if text else None
            out.append((value, text))
        return out

    def _follows_shape(self, end, path):
        """Whether only the solid knows where the frame is, in a part whose parameters can change it."""
        step, thing, _use = self._step_of(end, path)
        return step is not None and placing.origin_nums(step, thing) is None and bool(self.names[thing["id"]].rename)

    def _on_the_rim(self, part, rows):
        """(pick, snap) of the round edge whose centre and axis a frame has, for a joint that goes with it; or None."""
        from .. import joints

        on = joints.shape_owner(joints.any_element_ref(part)) or part
        frame = placement(rows)
        for k, edge in enumerate(on.Shape.Edges):
            if type(edge.Curve).__name__ != "Circle" or not edge.isClosed():
                continue
            pick = joints.Pick(part, on, "Edge%d" % (k + 1))
            stands = joints.global_placement(part).multiply(frame)
            snap = next((s for s in joints.snap_candidates(pick) if (s["point"] - stands.Base).Length < NEAR), None)
            if snap is None:
                continue
            axis = stands.Rotation.multVec(App.Vector(0, 0, 1))
            if snap["frame"].Rotation.multVec(App.Vector(0, 0, 1)).cross(axis).Length > NEAR:
                continue
            record = joints.snap_record(pick, snap)
            back = joints.global_of(pick.ref).inverse().Rotation
            for key, own in (("x", App.Vector(1, 0, 0)), ("z", App.Vector(0, 0, 1))):  # (the way it looks is the file's)
                record[key] = list(back.multVec(stands.Rotation.multVec(own)))
            return pick, dict(snap, record=record, frame=stands, oriented=True)
        return None

    def _standing_frame(self, end, rows, path, assembly):
        """The component that carries a frame of the assembly (or the world), with a small plane at it: grounded, but in
        an assembly that another one uses, where it goes with that."""
        from .. import components, joints

        key = "%s#%s.place" % (assembly["id"], end.get("frame") or "world")
        found = self._marked(key)
        if found is not None:
            return found
        holder = self.homes.get(assembly["id"]) if path else self._holder(assembly)
        title = "World" if end.get("world") else next(  # no-tr
            (f["title"] for f in assembly["frames"] if f["id"] == end["frame"]), end["frame"])  # fmt: skip
        part = components.new_component(self.doc, title, holder)
        build.mark(part, key)
        plane = part.newObject("Part::Plane", "Frame")
        plane.Length = plane.Width = MARK
        plane.Label = title
        plane.Placement = placement(rows).multiply(App.Placement(App.Vector(-MARK / 2, -MARK / 2, 0), App.Rotation()))
        build.mark(plane, key + ".plane")
        self.doc.recompute([plane, part])
        if not path:
            joints.ground(part)
        return part

    def _holder(self, assembly):
        """The component that the parts of the main assembly are in (None: the design itself)."""
        from .. import joints

        first = self.used.get(assembly["uses"][0]["id"])
        return joints.container_of(first) if first is not None else self.parent

    def _joint_origin(self, part, rows, nums, joint, word):
        """A joint origin on a component where the frame of the file is; its offsets follow the formulas of the
        frame's place."""
        from .. import bodies, joints

        ref = joints.any_element_ref(part)
        on = joints.shape_owner(ref) or part
        pick = joints.Pick(part, on, "")
        frame = placement(rows)
        offset, texts = {}, {}
        if nums and any(text for _v, text in nums):
            # (the offsets count along the frame's own axes)
            for key, axis in (("x", App.Vector(1, 0, 0)), ("y", App.Vector(0, 1, 0)), ("z", App.Vector(0, 0, 1))):
                way = frame.Rotation.multVec(axis)
                shares = [(c, value, text) for c, (value, text) in zip(way, nums) if abs(c) > 1e-9]
                offset[key] = sum(c * value for c, value, _t in shares)
                if any(text for _c, _v, text in shares):
                    texts[key] = " + ".join("%s * (%s)" % (values.digits(c), text or "%r mm" % value) for c, value, text in shares)
            frame = App.Placement(App.Vector(), frame.Rotation)
        at = joints.global_placement(part).multiply(frame)
        snap = {"kind": "asbuilt", "record": joints.as_built_record(at, pick.ref)}
        origin = joints.create_joint_origin(self.doc, pick, snap, offset)
        if texts:
            joints.set_offset_formulas(origin, texts, offset)
            joints.place_joint_origin(origin)
        origin.Label = "%s, %s side" % (joint["title"], word)
        build.mark(origin, "%s.%s" % (joint["key"], word))
        bodies.set_shown(origin, False)  # (the file shows none; the Browser's eye does)
        return origin

    def _stands_right(self, joint, obj, ends, path, assembly):
        """Whether both sides of a joint are where the frames of the file are now; None: ask how its parts lie to each
        other (two parts that hold each other where they stood)."""
        from .. import joints

        origins = [self._marked("%s.%s" % (joint["key"], word)) for word in ("standing", "moving")]
        grounded = not joints.is_joint(obj)
        if None in origins and (grounded or joints.fusion_type(obj) == "rigid" and self._as_built(obj)):
            if not grounded:
                return None
            origins = [None, None]
        holder = self.homes.get(assembly["id"]) if path else self._holder(assembly)
        around = holder.getGlobalPlacement() if holder is not None else App.Placement()
        places = []
        for word, index, origin in (("a", 1, origins[0]), ("b", 0, origins[1])):
            frame = self._own_frame(joint[word], ends, path)
            part = self._part_of(joint[word], path) if "use" in joint[word] else None
            if frame is None or (part is None and "use" in joint[word]):
                return True
            frame, away = placement(frame), placing.offset(joint, word)
            stands = part.getGlobalPlacement() if part is not None else around
            wanted = stands.multiply(frame)
            if grounded:
                places.append(wanted if away is None else wanted.multiply(placement(away)))
                continue
            if origin is not None:
                wanted, now = wanted if away is None else wanted.multiply(placement(away)), origin.getGlobalPlacement()
            else:  # (on an edge of the part: the offset is the joint's own)
                now = self._own_place(obj, index)
            if not same_place(wanted, now):
                return False
        if grounded:
            flip = App.Placement() if joint["same_way"] else App.Placement(App.Vector(), App.Rotation(App.Vector(1, 0, 0), 180))
            return same_place(places[0].multiply(flip), places[1])
        return True

    @staticmethod
    def _as_built(obj):
        return getattr(obj, "Fission180Type", "") == "AsBuiltJoint"

    @staticmethod
    def _own_place(obj, index):
        """Where the edge of a joint's side is now, looking the way of the joint."""
        from .. import joints

        ref = (obj.Reference1, obj.Reference2)[index]
        record = joints._json(obj, joints.PROPS["snap%d" % (index + 1)])
        return joints.global_of(ref).multiply(joints.local_placement(ref, record))

    # -- how it moves

    def _limits(self, made, joint, alone=False):
        """The range of a joint and where it stands. alone: its part stands there already (nothing else moves)."""
        from .. import joints

        told, at = joint.get("limits") or {}, joint.get("at") or {}
        slides = "x" if joint["kind"] == "pin_slot" else "z"
        for ours, theirs in (("angle", "turn"), ("slide", slides)):
            if theirs not in told or joint["kind"] == "planar" and ours == "slide":
                continue
            low, high = [None if v is None else values.number(v) for v in told[theirs]]
            joints.set_limits(made, **{ours: {"min": low, "max": high, "rest": None}})
        turn = values.number(at["turn"]) if "turn" in at else None
        slide = values.number(at[slides]) if slides in at and joint["kind"] != "planar" else None
        if (turn or slide or not alone and (turn, slide) != (None, None)) and not joint.get("close"):
            joints.drive(made, angle=turn, slide=slide, do_solve=not alone, links=not alone)

    def _close(self, going, path):
        """The rings: the joints that drive them keep their value, the free ones go where the ring closes."""
        from .. import joints

        made = [(j, self._joint_there(j, path)) for j in going]
        if any(one is None for j, one in made if j.get("close")):
            return  # (said already)
        self.doc.recompute()
        drivers = [(j, one, joints.value(one)) for j, one in made
                   if one is not None and not j.get("close") and not j.get("free") and joints.is_joint(one)
                   and joints.motions_of(one)]  # fmt: skip
        for _again in range(3):  # (the first answer of FreeCAD's solver is near, the next ones are exact)
            joints.solve(self.doc, hold=[one for _j, one, _v in drivers])
        open_ = [j["title"] for j, one in made if one is not None and joints.is_joint(one) and not joints.satisfied(one, 1e-3)]
        if open_:
            raise build.Cannot(tr("the ring does not close where the file puts its parts ({joints}).", joints=", ".join(open_)))
        for j, one, (angle, slide) in drivers:
            now = joints.value(one)
            if joints.has_angle(one) and abs(math.remainder(now[0] - angle, 360.0)) > 0.01 or (
                    joints.has_slide(one) and abs(now[1] - slide) > 0.01):  # fmt: skip
                raise build.Cannot(tr("the ring closes only when {joint} moves away from its value.", joint=j["title"]))

    # -- joints that move with others

    def _linked(self, joint, assembly, path):
        """follows: with ratio: or per_turn:, and the pitch of a screw, as Motion Links."""
        from .. import joints

        made = self._joint_there(joint, path)
        if made is None or not joints.is_joint(made):
            return  # (said already)
        for word in ("pitch", "follows"):  # (an update: a new one takes its place)
            old = self._marked("%s.%s" % (joint["key"], word))
            if old is not None:
                self.doc.removeObject(old.Name)
        if joint.get("pitch"):
            pitch = values.number(joint["pitch"])
            link = joints.create_motion_link(self.doc, made, made, 360.0, pitch, motion1="angle", motion2="slide")
            self._link_marked(link, joint, "pitch")
        if not joint.get("follows"):
            return
        name, _dot, motion = joint["follows"].partition(".")
        leader = next((j for j in assembly["joints"] if j["id"] == name), None)
        other = self._joint_there(leader, path) if leader is not None else None
        if other is None or not joints.is_joint(other):
            raise build.Cannot(tr("the joint {joint} that it follows is not there.", joint=joint["follows"]))
        mine = "slide" if joint["kind"] == "prismatic" else "angle"
        lead = "slide" if motion in ("x", "z") or leader["kind"] == "prismatic" else "angle"
        if joint.get("per_turn") is not None:
            if mine == lead:
                raise build.Cannot(tr("per_turn: joins a turn with a slide, and here both are the same."))
            far = values.number(joint["per_turn"])
            first, second = (360.0, far) if lead == "angle" else (far, 360.0)
        elif mine != lead:
            raise build.Cannot(tr("a turn that follows a slide needs per_turn:."))
        else:
            first, second = 1.0, values.number(joint["ratio"]) if joint.get("ratio") is not None else 1.0
        link = joints.create_motion_link(self.doc, other, made, first, second, motion1=lead, motion2=mine)
        self._link_marked(link, joint, "follows")

    def _link_marked(self, link, joint, word):
        link.Label = "%s, link" % joint["title"]
        build.mark(link, "%s.%s" % (joint["key"], word))
        log("partdown: %s follows by a Motion Link" % joint["title"])


def same_place(one, other):
    return all((one.multVec(p) - other.multVec(p)).Length < 1e-4
               for p in (App.Vector(), App.Vector(10, 0, 0), App.Vector(0, 10, 0)))  # fmt: skip


def placement(rows):
    return App.Placement(App.Matrix(*[v for row in rows for v in row], 0, 0, 0, 1))
