# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the GENERATIVE DESIGN workspace: one entry per ribbon command id, as in tips/simulation.py. The texts describe
what Fission 180's own dialogs do (generative_panels.py, generative_explore.py)."""

from ..i18n import tr

SPACE = "gen_space.png"
OUTCOMES = "gen_outcomes.png"

TIPS = {
    "Fission180_GenNewStudy": {
        "summary": tr("Start a study that finds light parts between the places you choose."),
        "what": (
            tr("A study holds what the part must have, what it must stay clear of, what pushes on it and how it may be made. Generate "
            "then works out several parts to choose from.")
        ),
        "steps": [
            tr("In DESIGN, make a body for each place the part must have, such as a boss round a bolt."),
            tr("Click New Study, then Keep and Avoid."),
            tr("Hold and load the kept bodies."),
            tr("Click Generate."),
        ],
        "tips": [tr("A design can have several studies; double-click one in the browser to work on it.")],
        "picture": OUTCOMES,
    },
    "Fission180_GenSettings": {
        "summary": tr("Name the study and set its detail, the room round the bodies and the thinnest wall."),
        "what": (
            tr("Detail says into how many small cubes the space is cut: Draft takes a minute or two, Fine much longer. Without a starting "
            "shape, the room round the kept bodies says how far the part may bulge out.")
        ),
        "steps": [tr("Pick a Detail."), tr("Untick Work out the room to type it."), tr("Tick No wall thinner than when the maker asks for it."), "Click OK."],
        "tips": [tr("Begin with Draft: it shows whether loads and space are right."),
                 tr("Round holes of kept bodies stay open leaves the bolts their way in.")],
        "picture": SPACE,
    },
    "Fission180_GenKeep": {
        "summary": tr("Choose the bodies the part must have, exactly as they are."),
        "what": tr("Kept bodies turn green. They are held and loaded, the new material grows between them, and every outcome has them in it unchanged."),
        "steps": [tr("Click Keep."), tr("Click each body the part must have."), "Click OK."],
        "tips": [tr("Keep them small: a ring round a bolt hole is enough."), tr("Click a body again to take it out.")],
        "picture": SPACE,
    },
    "Fission180_GenAvoid": {
        "summary": tr("Choose the bodies the part must stay clear of."),
        "what": tr("Avoided bodies turn red. No material goes there: other parts, a tool's way in, a cable's room."),
        "steps": [tr("Make a body as big as the room that must stay free."), tr("Click Avoid and then the body."), "Click OK."],
        "tips": [tr("Clearance in Study Settings leaves a gap round them.")],
        "picture": SPACE,
    },
    "Fission180_GenStart": {
        "summary": tr("Choose a body the part is made out of (optional)."),
        "what": tr("The part then stays inside this body, shown in yellow. Without one it may be anywhere in a box round the kept bodies."),
        "steps": [tr("Make a body as big as the part may be."), tr("Click Starting Shape and then the body."), "Click OK."],
        "tips": [tr("Good for a part that must fit a housing or a block of stock.")],
        "picture": SPACE,
    },
    "Fission180_GenSymmetry": {
        "summary": tr("Make the part the same on both sides of one, two or three planes."),
        "what": tr("The loads may differ from side to side: the part is made strong enough for all of them and is then the same on both sides."),
        "steps": [tr("Tick the directions across which both sides are the same."), tr("Leave the plane in the middle, or type its place."), "Click OK."],
        "tips": [tr("A bracket that is used left and right needs only one kind of part.")],
        "picture": SPACE,
    },
    "Fission180_GenPreviewSpace": {
        "summary": tr("Show where material may be before anything is worked out."),
        "what": tr("The space shows in see-through blue: the box or the starting shape without the avoided bodies and the bolt holes."),
        "steps": [tr("Click Preview Space."), tr("Look whether the space is big enough and nothing is in the way."), tr("Click it again to hide it.")],
        "tips": [tr("More room usually gives a lighter part.")],
        "picture": SPACE,
    },
    "Fission180_GenConstraints": {
        "summary": tr("Say where the part is held."),
        "what": tr("The same constraints as in Simulation, on the faces of kept bodies: Fixed for a tight bolt, Pin for one that can turn."),
        "steps": [tr("Click a hole or face of a kept body."), tr("Pick the kind."), "Click OK."],
        "tips": [tr("Each load case has constraints of its own.")],
        "picture": SPACE,
    },
    "Fission180_GenLoads": {
        "summary": tr("Say what pushes or pulls on the part."),
        "what": tr("The same loads as in Simulation, on the faces of kept bodies: force, pressure, moment, bearing load and more."),
        "steps": [tr("Click a hole or face of a kept body."), tr("Type how hard and pick the direction."), "Click OK."],
        "tips": [tr("A load that comes at another time goes into a load case of its own.")],
        "picture": SPACE,
    },
    "Fission180_GenLoadCase": {
        "summary": tr("Add loads that do not come at the same time as the others."),
        "what": tr("Every outcome has to be strong enough in each load case. The new one is active: loads and constraints go into it."),
        "steps": [tr("Click New Load Case."), tr("Add its constraints and loads."), tr("Double-click a load case in the browser to work on it.")],
        "tips": [tr("Clone Load Case in the browser copies the constraints too.")],
        "picture": SPACE,
    },
    "Fission180_GenGravity": {
        "summary": tr("Let the part carry its own weight too."),
        "what": tr("Matters for big, slow or fast moving parts; for a small bracket the weight is nothing beside the loads."),
        "steps": [tr("Tick Gravity."), tr("Pick the direction."), "Click OK."],
        "tips": [tr("A push of 5 g in one direction is a load case with gravity 5 times as strong.")],
        "picture": SPACE,
    },
    "Fission180_GenObjective": {
        "summary": tr("Say what counts: the lightest part that is strong enough, or the stiffest of a mass."),
        "what": (
            tr("The safety factor says how much more the part could carry before it bends for good. Each objective you tick "
            "gives outcomes of its own.")
        ),
        "steps": [tr("Tick A light part that is strong enough and type a Safety Factor."), tr("Tick It may move at most when bending matters."), "Click OK."],
        "tips": [tr("2 is usual for a part whose loads you know well."), tr("The Static Stress check at the end has the last word.")],
        "picture": OUTCOMES,
    },
    "Fission180_GenWays": {
        "summary": tr("Say how the part may be made: any way, 3D print, milling, cutting."),
        "what": (
            tr("Each way gives outcomes of its own that can be made so: a print without supports inside, a milled part where the tool "
            "reaches everything, a plate cut all the way through.")
        ),
        "steps": [tr("Tick the ways you have."), tr("Set the build direction or the sides the tool comes from."), "Click OK."],
        "tips": [tr("Two build directions give two outcomes to compare."), tr("Unrestricted is the lightest, and the hardest to make.")],
        "picture": OUTCOMES,
    },
    "Fission180_GenMaterials": {
        "summary": tr("Choose the materials to compare."),
        "what": tr("Each ticked material gives outcomes of its own. The last column says how strong it is for its weight."),
        "steps": [tr("Tick the materials you can get."), "Click OK."],
        "tips": [tr("Nothing ticked: the kept bodies' own material.")],
        "picture": OUTCOMES,
    },
    "Fission180_GenPrecheck": {
        "summary": tr("Check whether everything is there and see which outcomes there will be."),
        "what": tr("Lists what is missing in red and what to look at in yellow, and every outcome Generate would work out."),
        "steps": [tr("Click Pre-check."), tr("Do what the red lines say."), tr("Click Generate.")],
        "tips": [],
        "picture": OUTCOMES,
    },
    "Fission180_GenGenerate": {
        "summary": tr("Work out the outcomes on this computer."),
        "what": (
            tr("Each outcome takes some minutes and is then checked with an ordinary Static Stress study. The window stays usable "
            "meanwhile, and what is ready stays when you cancel the rest.")
        ),
        "steps": [tr("Click Generate and look at the list."), tr("Click Generate in the window."), tr("Go on working, or watch the shape grow."), tr("Click Explore.")],
        "tips": [tr("The little cross cancels one outcome only."), tr("Generating again replaces the outcomes of the same choices.")],
        "picture": OUTCOMES,
    },
    "Fission180_GenExplore": {
        "summary": tr("Compare the outcomes and put the best one into the design."),
        "what": (
            tr("Pictures, a table and a chart of weight against strength, with a recommendation and its reason. What you choose shows in the "
            "3D view, up to four side by side.")
        ),
        "steps": [tr("Click an outcome, or Ctrl+click up to four."), tr("Read how heavy, how strong and how it is made."), tr("Click Make a Body of It.")],
        "tips": [tr("The new body takes holes and fillets like any other."), tr("Not every part can be an editable form: about half did so far. The solid is always there."), tr("An outcome that failed its check is never recommended.")],
        "picture": OUTCOMES,
    },
}
