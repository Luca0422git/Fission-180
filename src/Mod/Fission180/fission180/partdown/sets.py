# SPDX-License-Identifier: LGPL-2.1-or-later
"""Several copies of a part and sets of frames in a planned Partdown assembly, written out one by one: a use with
`copies: 3` becomes the uses pins, pins[1] and pins[2], a joint of a set one joint for each (pure logic, no FreeCAD)."""

import copy

from .values import number
from ..i18n import tr, trn


def one_by_one(plan, tell):
    """Every use and joint of the plan stands for one part and one pair of frames then. tell(assembly, line, reason,
    level): "stop" when the line cannot be made, "note" for what Fission's joints do not have."""
    things = {t["id"]: t for t in plan["parts"] + plan["assemblies"]}
    many = {a["id"]: {u["id"]: u["copies"] for u in a["uses"]} for a in plan["assemblies"]}
    for assembly in plan["assemblies"]:
        joints, size = [], {}
        for joint in assembly["joints"]:
            made = _joints(joint, assembly, things, many)
            leader = (joint.get("follows") or "").partition(".")[0]
            if not isinstance(made, str) and size.get(leader, 1) > 1:
                made = tr("it follows a set of {count} joints: the file does not say which one.", count=size[leader])
            if isinstance(made, str):
                tell(assembly, joint, made, "stop")
                joints.append(dict(joint, cannot=made))
                continue
            size[joint["id"]] = len(made)
            joints += made
            for reason in _not_kept(joint):
                tell(assembly, joint, reason, "note")
        assembly["joints"] = joints
    for assembly in plan["assemblies"]:
        assembly["uses"] = [one for use in assembly["uses"] for one in _copies(use)]


def originals(plan):
    """An assembly that stands in the design only as a mirror image gets one use more, marked `aside`: its original, which
    Fission mirrors, among the construction shapes. (Those in it have theirs in there.)"""
    if not plan["assemblies"]:
        return
    things = {a["id"]: a for a in plan["assemblies"]}
    main, seen, aside = plan["assemblies"][-1], set(), []

    def walk(assembly):
        """The mirrored uses of assemblies in this one and in the originals that are in it."""
        found = []
        for use in assembly["uses"]:
            if "assembly" not in use or use.get("off"):
                continue
            if use["mirror"]:
                found.append(use)
            elif use["assembly"] not in seen:
                seen.add(use["assembly"])
                found += walk(things[use["assembly"]])
        return found

    waiting = walk(main)
    while waiting:
        use = next((u for u in waiting if u["assembly"] not in seen), None)
        if use is None:
            break
        name = use["assembly"]
        seen.add(name)
        own = "original of %s" % name.replace(".", "_")  # no-tr (no name in a file has a space)
        aside.append({"id": own, "op": use["op"], "key": "%s#%s" % (main["id"], own), "title": "Original of %s" % use["title"],  # no-tr
                      "file": use["file"], "line": use["line"], "text": use["text"], "note": None, "assembly": name, "mirror": None,
                      "copies": 1, "given": use["given"], "aside": True})  # fmt: skip
        waiting += walk(things[name])
    main["uses"] += aside


def _not_kept(joint):
    """What the file says of a joint that Fission's joints cannot hold."""
    limits = joint["limits"]
    if "lean" in limits:
        yield tr("Fission's Ball joint leans as far as it is moved: its limit is not kept.")
    if joint["kind"] in ("planar", "parallel") and any(k in limits for k in "xyz"):
        yield tr("Fission's Planar joint has no limits for its slides: they are not kept.")
    if joint.get("twist") is False:
        yield tr("Fission's Ball joint also turns about its own axis: twist: false is not kept.")
    if joint.get("motor"):
        yield tr("Fission's joints have no motors: the joint is there, its motor is not kept.")


def by_number(used, names):
    """`used` with the first of several copies under the name that a list by number gives it too: pins[0]."""
    return dict(used, **{name: used[name.replace("[0]", "")] for name in names or () if name.replace("[0]", "") in used})


def named(name, k):
    """pins, pins[1], pins[2]"""
    return name if not k else "%s[%d]" % (name, k)


def _copies(use):
    return [use if use["copies"] == 1 else _one(use, k, copies=1) for k in range(use["copies"])]


def _one(line, k, **more):
    title = line["title"] if not k else "%s %d" % (line["title"], k + 1)
    return dict(copy.deepcopy(line), id=named(line["id"], k), key=named(line["key"], k), title=title, **more)


def _joints(joint, assembly, things, many):
    """The joints that one line stands for, or why it cannot be."""
    ends = {}
    for side in ("a", "b"):
        ends[side] = _ends(joint[side], assembly, things, many)
        if isinstance(ends[side], str):
            return ends[side]
    a, b = len(ends["a"]), len(ends["b"])
    size = max(a, b)
    if min(a, b) not in (1, size):
        return tr("one side of it has {first} frames and the other {second}: they cannot be paired.", first=a, second=b)
    if size == 1:
        out = [joint]
    elif min(a, b) == 1 and not joint.get("close") and not _several_parts(ends["a" if a == size else "b"]):
        return trn(
            "one part cannot stand on {n} frame: use it with copies: {n}.",
            "one part cannot stand on {n} frames: use it with copies: {n}.",
            size,
        )
    else:
        out = [_one(joint, k) for k in range(size)]
    for k, one in enumerate(out):
        for side in ("a", "b"):
            one[side] = ends[side][k if len(ends[side]) > 1 else 0]
        for word in ("offset_a", "offset_b"):
            if isinstance(one.get(word), list):
                found = [place for number_, place in one[word] if number_ == k]
                one.pop(word)
                if found:
                    one[word] = found[-1]
    return out


def _several_parts(ends):
    return len({(e.get("use"), tuple(e.get("path", []))) for e in ends}) > 1


def _ends(end, assembly, things, many):
    """[end] for each frame that one side of a joint names."""
    if "use" not in end:
        return [end] if end.get("world") else _frames(end, assembly)
    chain, home = [end["use"]] + end.get("path", []), assembly
    counts = []
    for name in chain:
        counts.append(many[home["id"]][name])
        use = next(u for u in home["uses"] if u["id"] == name)
        home = things[use.get("part") or use.get("assembly")]
    out = _frames(end, home)
    if isinstance(out, str) or max(counts) == 1:
        return out
    if len(out) > 1 or sum(1 for n in counts if n > 1) > 1:
        return tr("several copies that have several frames each: the file does not say which one goes where.")
    at = next(i for i, n in enumerate(counts) if n > 1)
    found = []
    for k in range(counts[at]):
        names = chain[:at] + [named(chain[at], k)] + chain[at + 1:]
        one = dict(out[0], use=names[0])
        if len(names) > 1:
            one["path"] = names[1:]
        found.append(one)
    return found


def _frames(end, home):
    """[end] for each frame of the set that it names (`nth`: which one)."""
    steps = {s["id"]: s for s in home.get("steps", home.get("frames", []))}
    size = _size(steps[end["frame"]], steps)
    return [end] if size == 1 else [dict(end, nth=k) for k in range(size)]


def _size(step, steps):
    """How many frames a frame's line makes."""
    if "spin" in step:
        return int(number(step["spin"]["count"]))
    return max(1, sum(holes(steps.get(name), steps) for name in step.get("axis") or []))


def holes(step, steps):
    """How many holes a feature makes: the copies of a repeat, a spin or a mirror do not count the original."""
    op = (step or {}).get("op")
    if op == "hole":
        return len(step["at"])
    if op in ("repeat", "spin", "mirror"):
        each = sum(holes(steps.get(name), steps) for name in step["of"])
        times = 1 if op == "mirror" else len(step["at"]) - 1 if step.get("at") else int(number(step["count"])) - 1
        return each * times
    return 1
