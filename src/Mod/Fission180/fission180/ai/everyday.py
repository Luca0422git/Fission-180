# SPDX-License-Identifier: LGPL-2.1-or-later
"""What plan_approach makes of a request as people type it ("make it stronger", "a box for my
screws with a lid", "the holes are too tight"). approach_core knows the words of CAD; of twenty
requests in everyday words it named the wrong job for most (2026-12-22: "make me a hook" was
"shell", "stronger" a stress study only, "opens and closes" open_design).

Three small tables, all data: CHANGES (a wish about the open design: the steps that grant it),
THINGS (what must be known to make a thing, asked instead of "what is it for?", and the recipe
that is like it) and KNOW (a number everybody who makes such a thing needs). Pure Python; the
text is approach_core.normalise()'s."""

import re

_IT = r"(?:it|this|that|these|those|them|the|my)"

# (id, pattern, goal, [(tool, why, when)], [questions (id, question, default)], [notes])
CHANGES = (
    (
        "stronger",
        r"(?:make|made|be|is|needs?|want|get|bit|much|too) (?:\S+ ){0,4}?"
        r"(?:stronger|sturdier|stiffer|more rigid|tougher|weak|flimsy|bendy|wobbly)\b|"
        r"\b(?:keeps? |it )?(?:breaking|broke|snaps?|snapped|bends too much)\b",
        "make the part stronger",
        [
            ("render", "see where it is thin and where two walls meet in a sharp corner", None),
            ("set_sketch_dimension", "thicker where it bends: twice as thick is eight times as "
             "stiff (keep_through true keeps the holes open)", None),
            ("fillet", "round the inside corners: that is where it breaks", None),
            ("rib", "a rib or a gusset across the corner", "when it may take up that room"),
            ("create_study", "before and after compared (Static Stress)",
             "when the load is known"),
            ("check_design", "valid solids, no failed step", None),
        ],
        [("load", "What must it carry, and where did it bend or break?",
          "thicker walls and rounded inside corners, the outside size and the holes as they are")],
        ["Say what grew and by how much: something may have to fit beside it."],
    ),
    (
        "hole_fit",
        r"\b(?:holes?|screws?|bolts?|shaft|pin|fit|peg)\b.*\b(?:too (?:tight|small|loose|big|large|"
        r"wide|narrow)|(?:dont|don't|doesnt|doesn't|do not|does not|wont|won't|cant|can't) "
        r"(?:\S+ )?(?:go|fit)\S*|not fit\S*)|\btoo (?:tight|loose)\b",
        "change the size of holes that are there",
        [
            ("inspect_design", "which step made the holes, and their size now", None),
            ("set_sketch_dimension", "holes drawn in a sketch: every diameter in one call", None),
            ("edit_step", "holes made with hole: their size", "when they are hole steps"),
            ("check_design", "valid solids, no failed step", None),
        ],
        [],
        ["Change the holes that are there; a new hole over them leaves the old step behind."],
    ),
    (
        "no_support",
        r"\b(?:without|no|less|fewer|not need\w*|avoid\w*)(?: any)? supports?\b|\bsupport free\b|"
        r"\boverhangs?\b",
        "change the shape so that it prints without support",
        [
            ("check_print", "which faces need support, and whether turning it over is enough",
             None),
            ("chamfer", "a slope of 45 degrees under a ledge",
             "when an edge under the ledge can carry it"),
            ("revolve", "a cone under a round head (or loft, extrude with a taper)",
             "when the ledge goes round"),
            ("check_print", "nothing hangs free any more", None),
        ],
        [],
        [],
    ),
    (
        "comfort",
        r"\b(?:nicer|nice|comfortable|comfy|better|easier|softer|smoother|less sharp) "
        r"(?:to (?:hold|grip|touch|use)|in (?:the|my) hand)\b|\b(?:ergonomic|sharp edges|"
        r"hurts (?:my|to))\b",
        "make it comfortable to hold",
        [
            ("render", "its shape, and which edges a hand meets", None),
            ("fillet", "round the long edges as far as they go (edges, not faces: faces also "
             "rounds the holes in them)", None),
            ("check_design", "valid solids, no failed step", None),
        ],
        [],
        ["A grip is comfortable from about 25 to 40 mm across; leave holes and ends that meet "
         "other parts as they are, and say what got smaller."],
    ),
    (
        "resize",
        r"\b(?:half|double|twice|third|quarter|\d+(?:\.\d+)? ?(?:%|percent|times)) "
        r"(?:the |its |as )?(?:size|big|large|small|scale)\b|\bscale\w* (?:it|this|up|down)\b|"
        r"\b(?:\d+(?:\.\d+)? ?(?:%|percent)) (?:bigger|smaller|larger)\b",
        "make the whole part bigger or smaller",
        [
            ("inspect_design", "every size and place to change; a sketch \"fixed 10 mm off XY\" "
             "must move too (edit_step offset)", None),
            ("scale", "everything at once, holes too", "when nothing has to keep its size"),
            ("run_steps", "all the sizes in one call, a set_sketch_dimension per sketch",
             "when holes or walls keep theirs"),
            ("check_design", "one piece, no failed step", None),
        ],
        [],
        ["Holes that keep their size may fall outside a smaller plate or into each other: move "
         "them in, and say that they no longer line up with the old ones. Walls below about "
         "1.2 mm are too thin to print."],
    ),
    (
        "other_size",
        r"\b(?:but|just|same|only)\b.* (?:for|to fit|with|fits?) (?:an? )?\S*\d|"
        r"\b(?:change|make|adapt) %s (?:\S+ ){0,2}?(?:for|to fit) (?:an? )?\d" % _IT,
        "the same part for another size",
        [
            ("inspect_design", "what it is sized for now: every dimension", None),
            ("get_sketch", "which circle is which", "when the names do not tell"),
            ("run_steps", "all the sizes in one call, a set_sketch_dimension per sketch", None),
            ("edit_step", "a step's own number: how many a pattern makes, how deep a hole goes",
             "when it is not a sketch's size"),
            ("check_design", "valid solids, no failed step", None),
        ],
        [],
        ["Change this one, the person keeps the old with Save As. Say what it was sized for, "
         "what grew with it, and what stayed (the holes it is mounted with)."],
    ),
    (
        "words_on_it",
        r"\b(?:put|write|add|engrave|emboss|print|carve)\b (?:(?!hole|fillet)\S+ ){1,4}?"
        r"(?:on|onto|into|in) (?:%s|top|front|back)\b(?!.*\bholes?\b)" % _IT,
        "put words on the part",
        [
            ("query_geometry", "the flat face with room for them, and what is in the way", None),
            ("create_sketch", "on that face, geometry [] (words need nothing else in it)", None),
            ("sketch_text", "the words; the answer says from where to where they reach", None),
            ("extrude", "raised 0.6 to 1 mm, or cut 0.4 to 0.6 mm deep", None),
            ("render", "readable, not mirrored, clear of holes and edges", None),
        ],
        [("raised", "Raised or engraved?", "raised 0.8 mm")],
        ["Printed letters read well from about 6 mm high, in a bold font."],
    ),
    (
        "opens",
        r"\b(?:opens?|opened|opening) (?:and |or )?(?:closes?|again|up)\b|\bopen it\b|"
        r"\b(?:cant|can't|cannot|can not|how do i) (?:\S+ ){0,2}get (?:\S+ ){1,4}?in\b|"
        r"\b(?:in|into) (?:two|2) (?:halves|parts|pieces)\b|\badd a lid\b|\bneeds? a lid\b",
        "make it in two parts that open and close",
        [
            ("check_design", "a hollow that nothing opens shows here", None),
            ("construct_plane", "where it comes apart (OffsetPlane)", None),
            ("split_body", "the box and the lid", None),
            ("rename", "Base and Lid", None),
            ("lip", "a lip lines them up, 0.2 mm of room", None),
            ("snap_fit", "hooks that let go again; or boss and screws", None),
            ("interference", "closed, nothing overlaps", None),
        ],
        [("inside", "What goes in, how big is it, and where does its cable come out?",
          "the hollow as it is, no cable hole")],
        ["docs_read path recipes/snap-fit.md has hooks that work."],
    ),
    (
        "second_gear",
        r"\bgears?\b.*\b(?:goes with|go with|fits?|match\w*|mesh\w*|half as fast|twice as fast|"
        r"times as fast|slower|faster|ratio)\b",
        "a gear that runs with the one there",
        [
            ("inspect_design", "the gear's module, pressure angle, teeth, thickness and hole "
             "(detail full)", None),
            ("gear", "same module and pressure angle; half as fast is twice the teeth. Its "
             "answer says how far apart and how far turned", None),
            ("move_copy", "turn it so that a tooth meets a gap", None),
            ("interference", "in mesh, nothing overlaps", None),
        ],
        [],
        ["docs_read path recipes/gear-pair.md does the same. Printed gears need backlash: 0.1 "
         "to 0.2 mm."],
    ),
)  # fmt: skip

# (words, [(id, question, default)], recipe or "")
THINGS = (
    (("jar", "screw on", "screw cap", "screw lid", "bottle cap"),
     [("across", "The neck's thread, measured: outside diameter, pitch, and how much of it goes in?",
       "as measured on the jar")], "recipes/jar-with-screw-lid.md"),
    ((r"shelf(?! life)", "shelves"),
     [("size", "How deep is the shelf, what does it carry, and how many brackets hold it?",
       "200 mm deep, 10 kg on two brackets: legs of 150 and 100 mm, 40 mm wide, 2 mm steel")], ""),
    (("phone", "tablet", "ipad"),
     [("held", "How thick is it with its case, and does the charger have to stay in?",
       "up to 14 mm, upright or sideways, room for the plug")], ""),
    (("knob", "dial"),
     [("shaft", "How thick is the shaft, how thick over its flat, how long, and where does the flat point?",
       "6 mm across and 4.5 mm over the flat, 15 mm deep, the pointer at the flat")],
     "recipes/revolved-knob.md"),
    (("spacer", "standoff", "bushing", "washer"),
     [("across", "How wide outside, and does the screw slide through or grip?",
       "twice the screw's size across, a clearance hole")], ""),
    ((r"box(?=.* (?:lid|for|inside|to (?:put|keep)|compartments?) )", "case", "container", "enclosure", "organizer", "organiser"),
     [("inside", "What goes in: the inside length, width and height, loose or in compartments?",
       "about 115 x 75 x 35 mm inside, one space, a lid that lifts off")],
     "recipes/enclosure-with-lid.md"),
    (("clip", "cable", "clamp"),
     [("held", "How thick is what it holds, and what it sits on?",
       "a 4 mm cable; its opening smaller, so that it snaps in")], "recipes/snap-fit.md"),
    (("pipe", "tube", "rod", "pole", "broom"),
     [("held", "Its outside size measured (a pipe's name is often its inside)?",
       "the number given, as outside size, with 0.4 mm of room")], ""),
    (("hook", "hanger", "headphones", "headset", "coat"),
     [("held", "What hangs on it, how wide and heavy, and screws or tape on the wall?",
       "two screws of 4 mm, a hook 40 mm wide with a lip at its end")], ""),
    (("pot", "planter", "vase", "bowl", "cup"),
     [("size", "How wide and high, and does the water have to run out?",
       "100 mm across and 90 mm high, drain holes in a pot, a tray that is wider")], ""),
    (("pens", "pencils", "markers"),
     [("held", "What must fit in: how many, how big?",
       "ten or twelve pens, 80 mm across and 100 mm high, walls of 3 mm")], "recipes/pen-cup.md"),
    (("scissors", "holder", "stand", "tray", "rack"),
     [("held", "What must fit in: how many, how big?", "ordinary sizes, said in the answer")], ""),
    (("foot", "feet", "leg", "legs", "cap"),
     [("fit", "The leg's size measured, and are its corners rounded?",
       "the numbers given, with 0.4 mm of room, 15 mm up the leg")], ""),
)  # fmt: skip

NOUNS = (
    "adapter|adaptor|ball|base|bin|block|bottle|bowl|box|bracket|bushing|button|cap|case|clamp|"
    "clip|coaster|container|cover|cube|cup|dial|dish|disc|enclosure|foot|frame|gear|grip|handle|"
    "hanger|hinge|holder|hook|housing|key ?ring|knob|lamp|leg|lever|lid|mount|name ?plate|"
    "organi[sz]er|peg|phone stand|plate|plug|pot|rack|ring|shelf|spacer|spool|stand|"
    "standoff|stopper|tag|toy|tray|tube|vase|washer|wedge|wheel"
)
_NAMED = re.compile(
    r"^ (?:please |can you |could you |hi |hey )*(?:(?:make|create|design|model|build|print|draw|"
    r"i need|i want|i d like|give)(?: me| us)? )?(?:an? |some |one |two |new |another )*"
    r"(?:something (?:to|for|that)\b|(?:(?!(?:%s|for|on|in|of|with|to)\b)[a-z0-9.]+ ){0,3}?"
    r"(?:%s)s?\b)" % (_IT, NOUNS)
)
_TWO_PARTS = re.compile(r"\b(?:lid|cover)\b|\b(?:and|with) (?:the|a|an|its) (?:tray|saucer|cap)\b")

# clearance holes, ISO 273 medium: screw -> mm
CLEARANCE = (("2.5", 2.9), ("2", 2.4), ("3", 3.4), ("4", 4.5), ("5", 5.5), ("6", 6.6), ("8", 9.0),
             ("10", 11.0), ("12", 13.5))  # fmt: skip
# fans by their frame: mm between screw holes
FANS = {25: 20, 30: 24, 40: 32, 50: 40, 60: 50, 80: 71.5, 92: 82.5, 120: 105, 140: 124.5}


def change(text):
    """The wish about the open design that the request is, a row of CHANGES, or None."""
    for row in CHANGES:
        if re.search(row[1], text):
            return row
    return None


def names_a_thing(text):
    """ "hook for my headphones", "something to put my pens in", "small plant pot": a thing to
    make, without the "a" that approach_core looks for."""
    return bool(_NAMED.match(text))


def thing(text):
    """The first row of THINGS whose words the request has, or None."""
    for row in THINGS:
        if any(re.search(r"(?<![a-z])%s(?![a-z])" % word, text) for word in row[0]):
            return row
    return None


def know(text, change_id=""):
    """The numbers this request needs that nobody should have to remember, at most three."""
    out = []
    found = re.search(r"(?<![a-z0-9])m(\d+(?:\.5)?)(?![\d.]| ?m\b)", text)
    sizes = dict(CLEARANCE)
    if found and found.group(1) in sizes:
        size = found.group(1)
        out.append(
            "An M%s screw slides through a hole of %s mm (%s in a print that comes out tight)."
            % (size, sizes[size], "%.3g" % (sizes[size] + 0.3))
        )
    found = re.search(r"(\d+) ?(?:mm )?fan\b", text)
    if found and int(found.group(1)) in FANS:
        size = int(found.group(1))
        out.append(
            "A %d mm fan has its screw holes %s mm apart and blows through a round of about "
            "%d mm." % (size, FANS[size], size - 2)
        )
    if change_id in ("", "opens") and (
        _TWO_PARTS.search(text) or re.search(r"\b(?:snap|slide|fit)\w*\b", text)
    ):
        out.append(
            "Parts that come apart are bodies of their own (new_body; a component each when they "
            "move), 0.2 mm of room on each side where they slide into each other."
        )
    return out[:3]


def has_two_parts(text):
    """ "a box with a lid", "a pot and the tray under it"."""
    return bool(_TWO_PARTS.search(text))


def printed(text):
    """Whether it may well be 3D printed: nobody said otherwise."""
    return not re.search(
        r"\b(?:cnc|mill\w*|machin\w*|laser\w*|sheet metal|steel|alumin\w*|wood\w*|weld\w*|"
        r"mould\w*|cast)\b",
        text,
    )
