# SPDX-License-Identifier: LGPL-2.1-or-later
"""The designs of person_parts.py in two files: the outline and its Extrude drawn in one design, everything after it in
another that has the body by Insert Derive. The outline is changed there as a person does it (person_edits.py),
saved, and Update pressed here: every later step stays on its face and edge, or says that it is gone.
Compared with the same two designs made from the start.

  FISSION180_LINKED=hinge,lid   only these;  FISSION180_LINKED_EDITS=arc   only these edits
  FISSION180_LINKED_PART=1/3    the first of three shares
  FISSION180_LINKED_ID=c91752a3 as if the other design had got that id (FreeCAD gives each a random one, and the
                                names of the faces taken over are made with it: taken_over._call)

Last, the Extrude is turned round there, Update, and back, Update: all is as it was.
"""

import itertools
import os
import re
import tempfile
import time
import traceback

import FreeCAD as App

from Fission180Tests.headless import hard_edits as hard
from Fission180Tests.headless import person_edits, person_parts

# Their first body is also spoken of by a later step, by the name it has where it is drawn.
WHOLE = {"pipe_clamp", "folded_box"}


class Linked(hard.Part):
    def __init__(self, thing):
        self.thing = thing
        self.there = hard.Part(thing.name + "_there", lambda p: thing.steps(p)[:2], thing.values, thing.change, [])
        super().__init__(
            thing.name,
            lambda p: [{"op": "derive", "id": "imp", "run": self._derive(p)}] + thing.steps(p)[2:],
            thing.values, {"s1": _update}, [(n, v) for n, v in thing.edits if set(v) == {"s1"}],
        )  # fmt: skip

    def _derive(self, p):
        def run(b, _step):
            from fission180 import derive

            b.there = person_edits.Bench(self.there)
            b.there.path = tempfile.mkdtemp() + "/There.FCStd"
            b.there.start(dict(p, off=()))
            b.there.b.doc.saveAs(b.there.path)
            data = derive.read_source(b.there.path)
            made = derive.derive(b.doc, data, [k for k in data["items"] if k.startswith("body:")])
            b.doc.recompute()
            b.body = derive.result_bodies(made)[0]
            b.objects["imp"], b.ops["imp"] = b.body.Tip, "import"

        return run


def _update(b, _p):
    from fission180 import derive

    derive.update(derive.masters(b.doc)[0])


def _save(b, p):
    b.there.edit(dict(p, off=()), "changed there")
    b.there.b.doc.saveAs(b.there.path)


_update.before = _save


def turned(linked, count):
    """The other design's Extrude turned round and back."""
    from fission180 import timeline_ops

    since, base = time.time(), dict(linked.values)
    bench = person_edits.Bench(linked)
    bench.start(base)
    b, there = bench.b, bench.b.there.b
    extrude = next(o for o in there.objects.values() if "Reversed" in o.PropertiesList)
    for _twice in range(2):
        with timeline_ops.joined(there.doc, "turned"):
            extrude.Reversed = not extrude.Reversed
            timeline_ops.recompute(there.doc)
        there.doc.saveAs(b.there.path)
        with timeline_ops.joined(b.doc, "Update"):
            _update(b, base)
            timeline_ops.recompute(b.doc)
    count.edits += 1
    hard._say(count, linked.name, "turned", "back", bench.compare(base), since)
    bench.close()


def _with_id(wanted):
    """Every design read from now on is as if it had the id `wanted`."""
    from fission180 import taken_over

    origins = taken_over.origins
    taken_over.origins = lambda body: [
        re.sub(r"(^|\|)[0-9a-f]{8}:", lambda m: "%s%s:" % (m.group(1), wanted), text) for text in origins(body)
    ]


def main():
    from fission180 import doc_epoch, picks, undo_fast

    if os.environ.get("FISSION180_LINKED_ID"):
        _with_id(os.environ["FISSION180_LINKED_ID"])

    picks.install()
    doc_epoch.install()  # (as in the program: it tells what a change reached)
    undo_fast.install()
    hard.Bench = person_edits.Bench
    count, since = hard.Count(), time.time()
    names, edits = hard._list("FISSION180_LINKED"), hard._list("FISSION180_LINKED_EDITS")
    part, parts = (int(x) for x in os.environ.get("FISSION180_LINKED_PART", "1/1").split("/"))
    chosen = [q for q in person_parts.PARTS if (q.name in names if names else q.name not in WHOLE)]
    for one in itertools.islice(chosen, part - 1, None, parts):
        try:
            hard.there_and_back(Linked(one), count, edits)
            if not edits:
                turned(Linked(one), count)
        except Exception as exc:
            traceback.print_exc()
            print("\nhard BAD %s TEST: %s" % (one.name, exc), flush=True)
            count.add((one.name, "all"), [("TEST", "", "")])
        for doc in list(App.listDocuments()):
            App.closeDocument(doc)
    print("\nhard done parts %d edits %d looks %d %s in %.0f s" % (
        count.parts, count.edits, count.looks,
        " ".join("%s %d" % (k.lower(), count.of(k)) for k in hard.KINDS), time.time() - since),
        flush=True)  # fmt: skip
