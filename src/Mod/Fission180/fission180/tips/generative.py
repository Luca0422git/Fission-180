# SPDX-License-Identifier: LGPL-2.1-or-later
"""Tooltips of the GENERATIVE DESIGN workspace: one entry per ribbon command id, as in tips/simulation.py. The texts describe
what Fission 180's own dialogs do (generative_panels.py, generative_explore.py)."""

SPACE = "gen_space.png"
OUTCOMES = "gen_outcomes.png"

TIPS = {
    "Fission180_GenNewStudy": {
        "summary": "Start a study that finds light parts between the places you choose.",
        "what": (
            "A study holds what the part must have, what it must stay clear of, what pushes on it and how it may be made. Generate "
            "then works out several parts to choose from."
        ),
        "steps": [
            "In DESIGN, make a body for each place the part must have, such as a boss round a bolt.",
            "Click New Study, then Keep and Avoid.",
            "Hold and load the kept bodies.",
            "Click Generate.",
        ],
        "tips": ["A design can have several studies; double-click one in the browser to work on it."],
        "picture": OUTCOMES,
    },
    "Fission180_GenSettings": {
        "summary": "Name the study and set its detail, the room round the bodies and the thinnest wall.",
        "what": (
            "Detail says into how many small cubes the space is cut: Draft takes a minute or two, Fine much longer. Without a starting "
            "shape, the room round the kept bodies says how far the part may bulge out."
        ),
        "steps": ["Pick a Detail.", "Untick Work out the room to type it.", "Tick No wall thinner than when the maker asks for it.", "Click OK."],
        "tips": ["Begin with Draft: it shows whether loads and space are right.",
                 "Round holes of kept bodies stay open leaves the bolts their way in."],
        "picture": SPACE,
    },
    "Fission180_GenKeep": {
        "summary": "Choose the bodies the part must have, exactly as they are.",
        "what": "Kept bodies turn green. They are held and loaded, the new material grows between them, and every outcome has them in it unchanged.",
        "steps": ["Click Keep.", "Click each body the part must have.", "Click OK."],
        "tips": ["Keep them small: a ring round a bolt hole is enough.", "Click a body again to take it out."],
        "picture": SPACE,
    },
    "Fission180_GenAvoid": {
        "summary": "Choose the bodies the part must stay clear of.",
        "what": "Avoided bodies turn red. No material goes there: other parts, a tool's way in, a cable's room.",
        "steps": ["Make a body as big as the room that must stay free.", "Click Avoid and then the body.", "Click OK."],
        "tips": ["Clearance in Study Settings leaves a gap round them."],
        "picture": SPACE,
    },
    "Fission180_GenStart": {
        "summary": "Choose a body the part is made out of (optional).",
        "what": "The part then stays inside this body, shown in yellow. Without one it may be anywhere in a box round the kept bodies.",
        "steps": ["Make a body as big as the part may be.", "Click Starting Shape and then the body.", "Click OK."],
        "tips": ["Good for a part that must fit a housing or a block of stock."],
        "picture": SPACE,
    },
    "Fission180_GenSymmetry": {
        "summary": "Make the part the same on both sides of one, two or three planes.",
        "what": "The loads may differ from side to side: the part is made strong enough for all of them and is then the same on both sides.",
        "steps": ["Tick the directions across which both sides are the same.", "Leave the plane in the middle, or type its place.", "Click OK."],
        "tips": ["A bracket that is used left and right needs only one kind of part."],
        "picture": SPACE,
    },
    "Fission180_GenPreviewSpace": {
        "summary": "Show where material may be before anything is worked out.",
        "what": "The space shows in see-through blue: the box or the starting shape without the avoided bodies and the bolt holes.",
        "steps": ["Click Preview Space.", "Look whether the space is big enough and nothing is in the way.", "Click it again to hide it."],
        "tips": ["More room usually gives a lighter part."],
        "picture": SPACE,
    },
    "Fission180_GenConstraints": {
        "summary": "Say where the part is held.",
        "what": "The same constraints as in Simulation, on the faces of kept bodies: Fixed for a tight bolt, Pin for one that can turn.",
        "steps": ["Click a hole or face of a kept body.", "Pick the kind.", "Click OK."],
        "tips": ["Each load case has constraints of its own."],
        "picture": SPACE,
    },
    "Fission180_GenLoads": {
        "summary": "Say what pushes or pulls on the part.",
        "what": "The same loads as in Simulation, on the faces of kept bodies: force, pressure, moment, bearing load and more.",
        "steps": ["Click a hole or face of a kept body.", "Type how hard and pick the direction.", "Click OK."],
        "tips": ["A load that comes at another time goes into a load case of its own."],
        "picture": SPACE,
    },
    "Fission180_GenLoadCase": {
        "summary": "Add loads that do not come at the same time as the others.",
        "what": "Every outcome has to be strong enough in each load case. The new one is active: loads and constraints go into it.",
        "steps": ["Click New Load Case.", "Add its constraints and loads.", "Double-click a load case in the browser to work on it."],
        "tips": ["Clone Load Case in the browser copies the constraints too."],
        "picture": SPACE,
    },
    "Fission180_GenGravity": {
        "summary": "Let the part carry its own weight too.",
        "what": "Matters for big, slow or fast moving parts; for a small bracket the weight is nothing beside the loads.",
        "steps": ["Tick Gravity.", "Pick the direction.", "Click OK."],
        "tips": ["A push of 5 g in one direction is a load case with gravity 5 times as strong."],
        "picture": SPACE,
    },
    "Fission180_GenObjective": {
        "summary": "Say what counts: the lightest part that is strong enough, or the stiffest of a mass.",
        "what": (
            "The safety factor says how much more the part could carry before it bends for good. Each objective you tick "
            "gives outcomes of its own."
        ),
        "steps": ["Tick The lightest part and type a Safety Factor.", "Tick It may move at most when bending matters.", "Click OK."],
        "tips": ["2 is usual for a part whose loads you know well.", "The Static Stress check at the end has the last word."],
        "picture": OUTCOMES,
    },
    "Fission180_GenWays": {
        "summary": "Say how the part may be made: any way, 3D print, milling, cutting.",
        "what": (
            "Each way gives outcomes of its own that can be made so: a print without supports inside, a milled part where the tool "
            "reaches everything, a plate cut all the way through."
        ),
        "steps": ["Tick the ways you have.", "Set the build direction or the sides the tool comes from.", "Click OK."],
        "tips": ["Two build directions give two outcomes to compare.", "Unrestricted is the lightest, and the hardest to make."],
        "picture": OUTCOMES,
    },
    "Fission180_GenMaterials": {
        "summary": "Choose the materials to compare.",
        "what": "Each ticked material gives outcomes of its own. The last column says how strong it is for its weight.",
        "steps": ["Tick the materials you can get.", "Click OK."],
        "tips": ["Nothing ticked: the kept bodies' own material."],
        "picture": OUTCOMES,
    },
    "Fission180_GenPrecheck": {
        "summary": "Check whether everything is there and see which outcomes there will be.",
        "what": "Lists what is missing in red and what to look at in yellow, and every outcome Generate would work out.",
        "steps": ["Click Pre-check.", "Do what the red lines say.", "Click Generate."],
        "tips": [],
        "picture": OUTCOMES,
    },
    "Fission180_GenGenerate": {
        "summary": "Work out the outcomes on this computer.",
        "what": (
            "Each outcome takes some minutes and is then checked with an ordinary Static Stress study. The window stays usable "
            "meanwhile, and what is ready stays when you cancel the rest."
        ),
        "steps": ["Click Generate and look at the list.", "Click Generate in the window.", "Go on working, or watch the shape grow.", "Click Explore."],
        "tips": ["The little cross cancels one outcome only.", "Generating again replaces the outcomes of the same choices."],
        "picture": OUTCOMES,
    },
    "Fission180_GenExplore": {
        "summary": "Compare the outcomes and put the best one into the design.",
        "what": (
            "Pictures, a table and a chart of weight against strength, with a recommendation and its reason. What you choose shows in the "
            "3D view, up to four side by side."
        ),
        "steps": ["Click an outcome, or Ctrl+click up to four.", "Read how heavy, how strong and how it is made.", "Click Make a Body of It."],
        "tips": ["The new body takes holes and fillets like any other.", "Not every part can be an editable form: about half did so far. The solid is always there.", "An outcome that failed its check is never recommended."],
        "picture": OUTCOMES,
    },
}
