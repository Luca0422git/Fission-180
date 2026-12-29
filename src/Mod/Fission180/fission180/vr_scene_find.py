# SPDX-License-Identifier: LGPL-2.1-or-later
"""What VR looks for in the design's scene (vr_scene: handles, on-top nodes, a sketch's labels), found again without
searching all of it: while something changes (a part lit up by the laser, a joint that moves) vr_scene looks every few
seconds, and in a big design that took a tenth of a second, a jerk one sees in the headset.

Coin gives a node a new id whenever anything in it changes (its caches go by that), so a branch of the scene whose id is
the same holds what it held. Coin searches a branch as a whole the first time; from then on only the branches in it that
changed. What was found is kept as the way down to it (which child of which child): a branch that stands at another
place now is still right."""

# Groups whose children a search walks one by one, that can be looked at branch by branch. No others: Coin's kits hide
# theirs, a file or a VRML node has a search of its own. None of these is ever what is looked for itself.
OPEN = {"Separator", "Group", "Annotation", "SoFCSeparator", "SoFCSelectionRoot", "SoFCUnifiedSelection", "SoFCSelection"}
SWITCH = "Switch"
ALL, INHERITED = -3, -2  # SoSwitch.whichChild: every child is shown; as the switch above says
FEW = 16  # children: so many are the frame round a part (its place, a switch, its ways to show), not a list of parts
MANY = 50000  # branches known: begun anew (those of nodes that went stay in the list)


class _Branch:
    """`found` {question: [(way down, node)]} in a node, right while its id is `id`; `ids`: [(key, id, shown)] of its
    children, None when it is not one to look into."""

    __slots__ = ("id", "found", "ids")

    def __init__(self, node_id, found, ids):
        self.id, self.found, self.ids = node_id, found, ids


class Finder:
    """search(node) -> {question: [(way down from the node, what was found)]}: all of a branch, by Coin, with every one
    of `questions`. `everywhere`: those that also look at what is not shown."""

    def __init__(self, search, key, questions, everywhere=()):
        self.search, self.key = search, key
        self.questions, self.everywhere = tuple(questions), frozenset(everywhere)
        self.branches = {}  # {key of a node: _Branch}. (No node has an id that another one had: a new node in the
        self.searched = 0  # place of an old one is not taken for it.) searched: branches Coin searched so far (tests)

    def find(self, scene):
        """{question: [(way down from the scene, what was found)]}, in the order of a search."""
        if len(self.branches) > MANY:
            self.branches.clear()
        return self._look(scene).found

    def _look(self, node):
        key, node_id = self.key(node), node.getNodeId()
        old = self.branches.get(key)
        if old is not None and old.id == node_id:
            return old
        kind = _kind(node)
        if old is None or old.ids is None or kind is None:
            if node.getChildren() is not None:  # (a single node, a part's place say, is asked in a moment)
                self.searched += 1
            return self._note(node, key, node_id, kind, self.search(node))
        ids = self._children(node, kind)
        found = self._what_changed(node, ids, old)
        branch = self.branches[key] = _Branch(node_id, found, ids)
        return branch

    def _note(self, node, key, node_id, kind, found):
        """What was found in `node`, noted for it and for what is in it, as far down as its first list of parts."""
        ids = None if kind is None else self._children(node, kind)
        branch = self.branches[key] = _Branch(node_id, found, ids)
        if ids is not None and len(ids) <= FEW:
            parts = _by_child(found)
            for i, (child_key, child_id, shown) in enumerate(ids):
                child = node.getChild(i)
                inside = _kind(child) if shown else None  # (not shown: only half of what is in it was asked)
                if inside is not None:
                    self._note(child, child_key, child_id, inside, self._all(parts.get(i)))
        return branch

    def _what_changed(self, node, ids, old):
        was = {key: (i, child_id, shown) for i, (key, child_id, shown) in enumerate(old.ids)}
        parts, found = _by_child(old.found), self._all(None)
        for i, (key, child_id, shown) in enumerate(ids):
            then = was.get(key)
            if then is not None and then[1:] == (child_id, shown):
                inside = parts.get(then[0], {})
            else:
                inside = self._look(node.getChild(i)).found
            for question, ways in inside.items():
                if shown or question in self.everywhere:
                    found[question] += [((i,) + way, one) for way, one in ways]
        return found

    def _all(self, found):
        return {question: list((found or {}).get(question, ())) for question in self.questions}

    def _children(self, node, kind):
        which = node.whichChild.getValue() if kind == SWITCH else ALL
        children = (node.getChild(i) for i in range(node.getNumChildren()))
        return [(self.key(child), child.getNodeId(), which in (ALL, i)) for i, child in enumerate(children)]


def _kind(node):
    """The name of its type when it is a group to look into branch by branch, else None."""
    name = node.getTypeId().getName().getString()
    if name == SWITCH:
        return None if node.whichChild.getValue() == INHERITED else SWITCH
    return name if name in OPEN else None


def _by_child(found):
    """{number of the child: {question: [(way down from that child, what was found)]}}."""
    parts = {}
    for question, ways in found.items():
        for way, one in filter(lambda each: each[0], ways):
            parts.setdefault(way[0], {}).setdefault(question, []).append((way[1:], one))
    return parts
