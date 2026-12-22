"""Fuzzy ranking for the command search box, which commands each workspace's search lists, and
why a listed command cannot run now. Pure Python, no FreeCAD/Qt."""


def haystack(entry):
    return ("%s %s" % (entry.get("text", ""), entry.get("name", ""))).lower()


def _score_token(token, text):
    """Score one query token against text; None means no match."""
    index = text.find(token)
    if index >= 0:
        score = 100 - min(index, 50)
        if index == 0 or not text[index - 1].isalnum():
            score += 40  # starts a word
        return score
    # fall back to an in-order subsequence match ("flt" -> "fillet")
    pos = -1
    gaps = 0
    for ch in token:
        nxt = text.find(ch, pos + 1)
        if nxt < 0:
            return None
        if pos >= 0:
            gaps += nxt - pos - 1
        pos = nxt
    return max(1, 40 - gaps)


def score(query, entry):
    text = haystack(entry)
    tokens = query.lower().split()
    if not tokens:
        return 0
    total = 0
    for token in tokens:
        part = _score_token(token, text)
        if part is None:
            return None
        total += part
    # the whole phrase as the user typed it, in the name they see: first (Luca, 2026-11-04:
    # "Control Point Spline" ran FreeCAD's "Toggle B-Spline Control Point Weight")
    label = entry.get("text", "").lower()
    phrase = " ".join(tokens)
    if label == phrase:
        total += 400
    elif phrase in label:
        total += 200
    if entry.get("ribbon"):
        total += 30  # a Fission 180 menu entry before a FreeCAD command of the same words
    return total


def once(entries):
    """The entries without the ones a person reads as a repeat: a command listed under its
    own name although one of Fission 180's menus lists it already (book parity report:
    "Change Parameters" twice), and a second row with the same words and the same key (the
    first one stays: Fission 180's menu entries come first)."""
    in_menus = {e.get("name") for e in entries if e.get("ribbon")}
    seen, kept = set(), []
    for entry in entries:
        if not entry.get("ribbon") and entry.get("name") in in_menus:
            continue
        key = (" ".join(entry.get("text", "").lower().split()), entry.get("shortcut") or "")
        if key in seen:
            continue
        seen.add(key)
        kept.append(entry)
    return kept


# -- which commands a workspace's search lists -----------------------------------------------------
# Fusion's search (S) finds the commands of the workspace shown, nothing of another one (in
# MANUFACTURE it never offered Study Materials, a SIMULATION command that cannot run there:
# Fission 180's did, and choosing it did nothing). The ribbon tabs of each workspace (ribbon_ui
# shows one workspace's tabs at a time); Design's SKETCH and FLAT PATTERN tabs are Design's own.
WORKSPACE_TABS = {
    "design": (
        "solid",
        "surface",
        "mesh",
        "mesh_direct",
        "sheet_metal",
        "plastic",
        "utilities",
        "sketch",
        "flat_pattern",
    ),
    "drawing": ("drawing",),
    "simulation": ("sim_setup", "sim_results"),
    "manufacture": ("cam_milling",),
    "animation": ("anim_animation",),
}
# FreeCAD's own commands under their own names (beyond Fusion) belong to the workspace their
# workbench is for: a modelling workbench's to Design (UTILITIES > FREECAD TOOLS), TechDraw's to
# Drawing. FreeCAD's general ones (Std_: views, undo, files) and Fission 180's own commands that
# no ribbon tab lists are in every workspace.
FREECAD_WORKSPACE = {"TechDraw": "drawing", "CAM": "manufacture", "Path": "manufacture", "Fem": "simulation"}
EVERYWHERE = ("Std", "Fission180")
# Commands never asked whether they can run, never run and never listed: FreeCAD 1.1.4's
# Std_Expressions crashes FreeCAD when asked before its menu was ever made
# (StdCmdExpression::isActive uses its drop-down's actions; Fission 180 never builds FreeCAD's
# menus), and running it asks the same. Every command was asked in every workspace, inside an
# open sketch (and with its Line tool running) and inside 168 command dialogs of Design,
# Drawing, Simulation, Manufacture and Animation (2026-12-18): this one alone crashed.
NEVER_ASK = ("Std_Expressions",)


def tab_workspace(tab_id):
    """The workspace a ribbon tab belongs to, or None for a tab of none."""
    for workspace, tabs in WORKSPACE_TABS.items():
        if tab_id in tabs:
            return workspace
    return None


def shown_workspace(tab_ids):
    """The workspace the window shows, from the ribbon tabs shown: another workspace's tab
    shown means that workspace (they never show together with Design's), else Design."""
    for tab_id in tab_ids:
        workspace = tab_workspace(tab_id)
        if workspace not in (None, "design"):
            return workspace
    return "design"


def command_workspace(name):
    """The workspace a command under its own name belongs to, or None for every workspace."""
    prefix, sep, _rest = name.partition("_")
    if not sep or prefix in EVERYWHERE:
        return None
    return FREECAD_WORKSPACE.get(prefix, "design")


def for_workspace(entries, workspace):
    """The entries the search lists in `workspace`: Fission 180's menu entries of its tabs
    (an entry's "workspaces": the workspaces whose tabs list it; none given: every one), and
    the commands under their own names that belong to it or to every workspace (a command
    another workspace's menus list belongs to that one)."""
    menus = {}
    for entry in entries:
        if entry.get("ribbon") and entry.get("workspaces"):
            menus.setdefault(entry.get("name"), set()).update(entry["workspaces"])
    kept = []
    for entry in entries:
        name = entry.get("name") or ""
        if name in NEVER_ASK:
            continue
        if entry.get("ribbon"):
            spaces = entry.get("workspaces")
            if spaces and workspace not in spaces:
                continue
        elif name in menus:
            if workspace not in menus[name]:
                continue
        else:
            home = command_workspace(name)
            if home is not None and home != workspace:
                continue
        kept.append(entry)
    return kept


# -- why a command listed cannot run now -----------------------------------------------------------
NO_DESIGN = "Open a design or start a new one first."
SKETCH_ONLY = "Works inside a sketch: open a sketch, or start one with Create Sketch."
RESULTS_ONLY = "Works on a solved study: Solve it first (SOLVE > Solve), then its results show."
REBUILD_ONLY = "Only while a design is being rebuilt (UTILITIES > AI > Rebuild with Timeline (AI)...)."
SELECTION = "Select a body, component or sketch first."
TWO_PARTS = "Needs two bodies or components in the design."
CONFIGURED = "Needs a configured design: start one with CONFIGURE > Create Configured Design."
GENERIC = "Not available here now: it needs something selected first, or another kind of design."
# Fission 180's commands that are often greyed, and what they wait for (their IsActive)
WHY = {
    "Fission180_DriveJoints": "Needs a joint that moves (not Rigid): add one with ASSEMBLE > Joint.",
    "Fission180_MotionStudy": "Needs a joint that moves (not Rigid): add one with ASSEMBLE > Joint.",
    "Fission180_MotionLink": "Needs two joints that move (not Rigid): add them with ASSEMBLE > Joint.",
    "Fission180_CapturePosition": "Nothing has moved since the last position (or there are no joints yet).",
    "Fission180_RevertPosition": "Nothing has moved since the last position (or there are no joints yet).",
    "Fission180_Joint": TWO_PARTS,
    "Fission180_AsBuiltJoint": TWO_PARTS,
    "Fission180_RigidGroup": TWO_PARTS,
    "Fission180_TangentRelationship": TWO_PARTS,
    "Fission180_NewContactSet": TWO_PARTS,
    "Fission180_JointOrigin": "Needs a body or component in the design to put it on.",
    "Fission180_ConfigurationTable": CONFIGURED,
    "Fission180_ExportConfigurations": CONFIGURED,
    "Fission180_FindInBrowser": SELECTION,
    "Fission180_FindInWindow": SELECTION,
    "Fission180_CompareReference": REBUILD_ONLY,
    "Fission180_FinishRebuild": REBUILD_ONLY,
    "Fission180_StopRebuild": REBUILD_ONLY,
    "Fission180_FinishBaseFeature": "Only while a base feature is open (Create Base Feature).",
    "Fission180_VR": "This copy of Fission 180 was built without VR.",
}
# a menu entry's note that says when it works ("Only for a study solved with ..."): its reason
CONDITION_STARTS = ("only ", "needs ", "works ")


def is_sketch_command(name):
    return name.startswith("Sketcher_") or name.startswith("Fission180_Sketch")


def why_greyed(name, note="", facts=None):
    """Why the command `name` cannot run now, in plain words for the search's greyed row.
    `note`: its menu entry's note (the ribbon's tooltip line); `facts`: what the window shows
    {"design": a design is open, "sketch": a sketch is open, "results": a study's results
    show}."""
    facts = facts or {}
    if not facts.get("design", True):
        return NO_DESIGN
    if is_sketch_command(name) and not facts.get("sketch"):
        return SKETCH_ONLY
    if name.startswith("Fission180_SimResults") and not facts.get("results"):
        return RESULTS_ONLY
    if name in WHY:
        return WHY[name]
    note = (note or "").strip()
    if note.lower().startswith(CONDITION_STARTS):
        return note if note.endswith(".") else note + "."
    return GENERIC


def rank(query, entries, limit=30):
    """Best matches first, each row once. An empty query returns entries alphabetically."""
    if not query.strip():
        return once(sorted(entries, key=lambda e: e.get("text", "").lower()))[:limit]
    scored = []
    for entry in entries:
        value = score(query, entry)
        if value is not None:
            scored.append((-value, len(haystack(entry)), entry))
    scored.sort(key=lambda t: (t[0], t[1]))
    return once([entry for _, _, entry in scored])[:limit]
