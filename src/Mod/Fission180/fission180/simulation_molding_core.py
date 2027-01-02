# SPDX-License-Identifier: LGPL-2.1-or-later
"""Injection Molding: the plastics, the rules and the sentences of the fill estimate, without FreeCAD and
without Qt. The numbers of the flow are in simulation_molding_flow.py, the study's side in
simulation_molding.py, the window's in simulation_molding_ui.py. Spec:
docs/fission180/dev/briefs/track-h4-molding.md; where every number of a plastic comes from:
docs/fission180/dev/research/fusion-injection-molding.md, part C.

Units: °C, s, mm, MPa, N, g; viscosity in Pa s in the table and MPa s in the flow."""

import math

from . import simulation_core as core
from .i18n import language, pair, tfmt, tjoin, tr, trn

fmt = core.fmt

KIND = "injection_molding"
FAMILY = "molding"
LOCATION = "injection_location"

ESTIMATE = tr("Estimate")
LIMITS = (
    tr("This is an estimate: a pressure or a cooling time can easily be off by 30 %. "
    "It follows typical values of a kind of plastic, not of one grade, and leaves out the runner and the gate, "
    "packing, shrinkage and warping. Ask the molder before a mold is made.")
)
LEFT_OUT = (
    tr("Runner, sprue and gate, packing, shrinkage, warping, fibres, jetting and cooling "
    "channels are left out.")
)

# -- the plastics ----------------------------------------------------------------------------------------
# By the key of the material library. viscosity: Cross-WLF n, τ* (Pa), D1 (Pa s), D2 (K), A1, A2 (K).
# conducts W/(m K), heat J/(kg K) and dense kg/m3 of the melt; eject: °C at which it is stiff enough to be
# pushed out (it counts as set below that, or below `sets` where that is another). cools (mm2/s): how fast
# heat leaves a wall that sets, where that is not conducts / (dense x heat): polypropylene crystallizes, and
# the heat of that has to go too. stress (MPa) and rate (1/s): the usual limits before the
# plastic is damaged. source: the research's letters. grade: (how the grade behind the viscosity flows, the
# melt flow rate of its data sheet in g/10 min, the least and most of ordinary molding grades), where it is not an
# ordinary one (grade_text). No full set of constants of an ordinary grade that agrees with its melt flow rate was
# found (the parity page says what was looked at).
PLASTICS = {
    "abs": {
        "name": "ABS",
        "viscosity": (0.289, 3.48e4, 8.62e11, 373.15, 24.96, 51.6),
        "melt": (220.0, 260.0),
        "mold": (30.0, 60.0),
        "eject": 91.0,
        "conducts": 0.202,
        "heat": 2570.0,
        "dense": 927.0,
        "stress": 0.30,
        "rate": 50000.0,
        "source": tr("viscosity: J. Polymers 2013, 720209; the rest: data sheet of Terluran GP-22; limits: Moldex3D"),
    },
    "polypropylene": {
        "name": tr("Polypropylene"),
        "viscosity": (0.26, 34523.77, 5645.56, 497.53, 7.08, 249.86),
        "melt": (200.0, 280.0),
        "mold": (20.0, 80.0),
        "eject": 95.0,
        "sets": 108.0,
        "cools": 0.083,
        "conducts": 0.22,
        "heat": 2667.0,
        "dense": 784.0,
        "stress": 0.25,
        "rate": 100000.0,
        "grade": ("stiff-flowing", 2.0, (10.0, 25.0)),
        # (cools: 0.083 in engicalchub.com's cooling guide, 0.07 to 0.10 in calculatorlib.com's; eject: 80 to
        # 100 °C in both. The melt's own numbers and a filled grade's 108 °C gave 5.5 s for a 2 mm wall, less than
        # ABS; now 8.2 s)
        "source": tr("viscosity: PP505P (a stiff-flowing grade), PAMM 2024, 202400101; sets at: a filled grade "
        "(Isofil H 40 C2 F); cooling: engicalchub.com, calculatorlib.com; limits: Moldex3D"),
    },
    "polystyrene": {
        "name": tr("Polystyrene"),
        "viscosity": (0.372, 21765.5, 4.325e10, 373.15, 25.245, 51.6),
        "melt": (180.0, 260.0),
        "mold": (20.0, 50.0),
        "eject": 96.0,
        "conducts": 0.155,
        "heat": 2300.0,
        "dense": 936.0,
        "stress": 0.25,
        "rate": 40000.0,
        "grade": ("easy-flowing", 14.0, (4.0, 10.0)),
        "source": tr("viscosity: Styron 615 (an easy-flowing grade), University of Michigan; the rest: data sheet of Styrolution PS 158N; "
        "limits: Moldex3D"),
    },
}
DEFAULT_PLASTIC = "abs"

def plastic_names():
    names = [row["name"] for row in PLASTICS.values()]
    return core.either([tjoin(", ", names[:-1]), names[-1]])


def no_data(name):
    return tr(
        "{material}: how its melt flows is not known here, so its filling cannot be estimated. Choose {plastics} in "
        "Study Materials.", material=name, plastics=plastic_names()
    )


def middle(span):
    return 0.5 * (span[0] + span[1])


def grade_times(plastic):
    """Roughly how many times the pressure of this melt an ordinary grade of the plastic needs, None where this
    is an ordinary one. A melt flow rate is measured at one stress; of two melts that thin alike the one that
    flows r times as fast there needs r^-n of the pressure where it thins (n: the Cross law's)."""
    if not plastic.get("grade"):
        return None
    _kind, flow, (least, most) = plastic["grade"]
    return (flow / math.sqrt(least * most)) ** plastic["viscosity"][0]


def grade_text(plastic):
    """What a beginner has to know who reads only "Polypropylene"; "" where there is nothing to say."""
    times = grade_times(plastic)
    if times is None:
        return ""
    what = {"plastic": plastic["name"].lower(), "times": fmt(round(times, 1))}
    if plastic["grade"][0] == "easy-flowing":
        return tr("The numbers for {plastic} follow an easy-flowing grade; an ordinary one needs roughly {times} times "
                  "the pressure.", **what)
    return tr("The numbers for {plastic} follow a stiff-flowing grade; an ordinary one needs roughly {times} times "
              "the pressure.", **what)


def spread(plastic):
    """How fast heat goes through the melt (mm2/s)."""
    return plastic["conducts"] / (plastic["dense"] * plastic["heat"]) * 1e6


def cools(plastic):
    """How fast a wall gives its heat to the mold until it can be pushed out (mm2/s)."""
    return plastic.get("cools") or spread(plastic)


def _log_still(plastic, celsius):
    """The logarithm of the viscosity (Pa s) of the melt at rest."""
    import numpy as np

    _n, _tau, d1, d2, a1, a2 = plastic["viscosity"]
    above = np.asarray(celsius, dtype=float) + 273.15 - d2
    # (the law has no value far below its reference temperature, where the plastic is glass)
    return math.log(d1) - a1 * above / np.maximum(a2 + above, 1.0)


def viscosity(plastic, celsius):
    """rate (1/s) -> MPa s of the melt at a temperature (the Cross law)."""
    n, tau, *_rest = plastic["viscosity"]
    still = math.exp(float(_log_still(plastic, celsius)))

    def law(rate):
        return 1e-6 * still / (1.0 + (still * rate / tau) ** (1.0 - n))

    return law


def thicker(plastic, melt):
    """celsius -> how many times as viscous as at the melt temperature."""
    import numpy as np

    hot = float(_log_still(plastic, melt))

    def law(celsius):
        return np.exp(np.clip(_log_still(plastic, celsius) - hot, 0.0, 200.0))

    return law


# How much more than evenly the heat of shearing works: it arises where the melt shears, and that is
# where it thins. Found by comparing with a full numerical solution of the flow, the conduction and the
# shearing across a wall (Fission180Tests/unit/molding_reference.py): the same number for all plastics.
# It is set for fills up to about as slow as Automatic; slower ones come out too low (SLOW).
HEAT_COUNTS = 1.33


def softens(plastic, celsius):
    """MPa: the pressure whose shearing makes the melt e times as thin (Melt.softens)."""
    n, _tau, _d1, d2, a1, a2 = plastic["viscosity"]
    steep = a1 * a2 / (a2 + celsius + 273.15 - d2) ** 2  # (1/K: how the melt at rest thins)
    warms = plastic["dense"] * plastic["heat"] * 1e-6  # MPa per K
    return warms / (HEAT_COUNTS * n * steep)


def material_lines(key, name, say=None):
    """What a study knows of a plastic, for Study Materials. say(°C): as the design shows it."""
    say = say or (lambda t: "%s °C" % fmt(t))
    row = PLASTICS.get(key)
    if row is None:
        return [no_data(name)]
    return [
        tr("Material: {name}", name=row["name"]),
        tr("Melt Temperature: usual {least} to {most}.", **_span(row["melt"], say)),
        tr("Mold Surface Temperature: usual {least} to {most}.", **_span(row["mold"], say)),
        tr("Stiff enough to push out below {temperature}.", temperature=say(row["eject"])),
        *([grade_text(row)] if row.get("grade") else []),
        tr("Typical values of this kind of plastic, not of one grade. From: {source}.", source=row["source"]),
    ]


# -- the settings ----------------------------------------------------------------------------------------
# A study's "molding" settings (simulation_core.DEFAULT_SETTINGS); 0: what the plastic or the solver says
SETTINGS = core.DEFAULT_SETTINGS["molding"]
FLAT = "flat"  # (Automatic, of a part that is turned: square to its largest flat side)
OPENINGS = (("auto", tr("Automatic")), ("x", "X"), ("y", "Y"), ("z", "Z"))
SHORTEST, LONGEST = 0.01, 600.0  # s
MOST_PRESSURE = 500.0  # MPa: no machine gives more


def clean(opts):
    """The molding settings with everything in its range."""
    out = dict(SETTINGS)
    out.update({k: v for k, v in (opts or {}).items() if k in SETTINGS})
    seconds = float(out["injection_time"])
    out["injection_time"] = 0.0 if seconds <= 0 else min(max(seconds, SHORTEST), LONGEST)
    for key in ("melt_temperature", "mold_temperature"):
        out[key] = min(max(float(out[key]), 0.0), 500.0)
    out["max_pressure"] = min(max(float(out["max_pressure"]), 1.0), MOST_PRESSURE)
    if out["opening"] not in dict(OPENINGS):
        out["opening"] = "auto"
    return out


def process(opts, plastic):
    """{"melt", "mold" (°C), "seconds" (0: Automatic), "highest" (MPa), "opening"} a solve uses."""
    opts = clean(opts)
    return {
        "melt": opts["melt_temperature"] or middle(plastic["melt"]),
        "mold": opts["mold_temperature"] or middle(plastic["mold"]),
        "seconds": opts["injection_time"],
        "highest": opts["max_pressure"],
        "opening": opts["opening"],
    }


def checks(opts, plastic, locations, bodies, degrees=None):
    """[(level, sentence)] for the pre-check. plastic: its row or None (said elsewhere); locations: how many
    injection locations; bodies: how many bodies; degrees(°C): a temperature as the design shows it.
    """
    say = degrees or (lambda t: "%s °C" % fmt(t))
    out = []
    if bodies > 1:
        out.append(("error", ONE_BODY % bodies))
    if not locations:
        out.append(("error", NO_LOCATION))
    if plastic is None:
        return out
    now = process(opts, plastic)
    name = plastic["name"]
    if now["mold"] >= plastic["eject"]:
        out.append(
            (
                "error",
                tr("The mold is at {temperature}, but {plastic} only sets below {limit}, so it would never get stiff: make the Mold "
                "Surface Temperature lower.", temperature=say(now["mold"]), plastic=name, limit=say(plastic["eject"])),
            )
        )
    if now["melt"] <= max(plastic["eject"], plastic.get("sets", 0.0)):
        out.append(
            (
                "error",
                tr("{plastic} does not flow at {temperature}: make the Melt Temperature higher (usual: {least} to {most}).",
                   plastic=name, temperature=say(now["melt"]), **_span(plastic["melt"], say)),
            )
        )
    elif not plastic["melt"][0] <= now["melt"] <= plastic["melt"][1]:
        out.append(
            (
                "warning",
                tr("A Melt Temperature of {temperature} is unusual for {plastic}; usual is {least} to {most}.",
                   temperature=say(now["melt"]), plastic=name, **_span(plastic["melt"], say)),
            )
        )
    if (
        now["mold"] < plastic["eject"]
        and not plastic["mold"][0] <= now["mold"] <= plastic["mold"][1]
    ):
        out.append(
            (
                "warning",
                tr("A Mold Surface Temperature of {temperature} is unusual for {plastic}; usual is {least} to {most}.",
                   temperature=say(now["mold"]), plastic=name, **_span(plastic["mold"], say)),
            )
        )
    return out


def _span(span, say):
    return {"least": say(span[0]), "most": say(span[1])}


ONE_BODY = (
    tr("An Injection Molding study is for one part, and this one has %d bodies: leave the others out (Study "
    "Materials > In Study), or make a study for each.")
)
NO_LOCATION = tr("The plastic has no way in: click where it comes in (Injection Locations).")
NO_LOADS = (
    tr("Only molten plastic moves in an Injection Molding study: no forces, nothing to hold and no contacts. Use "
    "Injection Locations and Process Settings.")
)
NEXT_LOCATION = tr("Next: LOADS > Injection Locations, to click where the plastic comes in.")
NEXT_READY = tr("Ready: SOLVE estimates how it fills.")
LOCATIONS_FOR = tr("Injection Locations and Process Settings are for an Injection Molding study (New Simulation Study).")
NO_ADAPTIVE = (
    tr("Adaptive refinement is not for Injection Molding studies. Make the Average Element Size smaller and "
    "compare the pressures.")
)
NO_WARP = (
    tr("Warping and packing are not estimated: they need how the plastic shrinks under pressure, which this "
    "estimate does not follow.")
)
SETTINGS_ELSEWHERE = tr("Temperatures, time and the machine's pressure: MANAGE > Process Settings.")
NEEDS_SCIPY = (
    tr("Injection Molding needs numpy and SciPy, which this installation does not have (they come with the "
    "program on Windows and Linux).")
)

# -- the results -----------------------------------------------------------------------------------------
RESULTS = core.MOLD_RESULTS
KEYS = tuple(key for key, _title, _unit in RESULTS)
# What each means, for the results list and the help
MEANS = {
    "fill_time": tr("When the melt gets to each place. Grey: it never does."),
    "fill_confidence": tr("How surely each place fills: 100 % while the pressure stays under half of what the "
    "machine can give, 0 % at all of it; less too where much of the wall sets."),
    "fill_pressure": tr("The pressure in the melt when the machine stops pushing at a set speed."),
    "solidified": tr("How much of the wall has set when the part is full."),
    "eject_time": tr("How long until the middle of the wall is stiff enough to push the part out."),
    "weld_lines": tr("Where melt that went round an opening, or came in at two places, meets again, by the angle "
    "between the two: 180 is head-on. A weak and visible line. Fronts that close behind a thick rim are not told."),
    "air_traps": tr("Coloured: places that fill later than everything around them. Air is shut in there unless "
    "the mold has a gap."),
    "wall_thickness": tr("The wall as the melt feels it. Even walls fill and cool evenly."),
}
HALF = 0.5  # of the machine's pressure: Fusion's help asks to stay below it
HARD = 0.8  # of it: difficult
SET_LEAST, SET_MOST = 0.25, 0.5  # share of the wall that has set: fine below, no confidence above
WELD = 45.0  # degrees between two fronts from where it counts as a line


def confidence(pressure_share, set_share):
    """0 to 1 (numpy arrays): how surely a place fills, from the share of the machine's pressure needed when
    the melt gets there and the share of the wall that has set."""
    import numpy as np

    by_pressure = np.clip((1.0 - pressure_share) / (1.0 - HALF), 0.0, 1.0)
    by_skin = np.clip((SET_MOST - set_share) / (SET_MOST - SET_LEAST), 0.0, 1.0)
    return np.minimum(by_pressure, by_skin)


VERDICTS = {
    "easy": ("above", tr("Fills easily")),
    "hard": ("meets", tr("Fills, but it is difficult")),
    "unlikely": ("meets", tr("Only just fills")),
    "short": ("below", tr("Does not fill")),
}


def verdict(filled, pressure_share, set_share):
    """ "easy", "hard", "unlikely" or "short" (Fusion's four answers) of a whole fill."""
    if filled < FILLED:
        return "short"
    if pressure_share >= 0.999 or set_share >= SET_MOST:
        return "unlikely"
    if pressure_share > HALF or set_share > SET_LEAST:
        return "hard"
    return "easy"


# A fill slower than SLOW times the Automatic one comes out too low, and the more so the slower it is:
# by up to about too_low (455 of 468 cases). Measured against our own full solution of a slot (Fission180Tests/unit/molding_reference.py;
# the parity page has the numbers). Every sentence with its pressure says so (is_slow).
SLOW = 1.5
FILLED = 0.995  # (what is left are the last corners of the mesh)


def is_slow(fill):
    """Whether the injection time was typed so long that the pressure is only a lower bound."""
    return bool(
        fill.get("typed") and fill.get("automatic") and fill["typed"] > SLOW * fill["automatic"]
    )


def too_low(fill):
    """The share by which the pressure of a slow fill can be too low, 0 for one that is not slow."""
    if not is_slow(fill):
        return 0.0
    return min(0.12 + 0.22 * math.log(fill["typed"] / fill["automatic"]), 0.8)


def most_pressure(fill):
    """MPa: what the injection pressure of a slow fill can really be; the pressure itself for others."""
    return fill["pressure"] / (1.0 - too_low(fill))


def pressure_text(fill, say):
    """The injection pressure, with "at least" where it is known to come out too low."""
    pressure = say(fill["pressure"])
    return tr("at least {pressure}", pressure=pressure) if is_slow(fill) else pressure


def slow_text(fill, say):
    return (
        tr("The injection time is {times} times the Automatic one ({automatic}). For a fill that slow this estimate comes out up "
        "to about {percent} % too low: the pressure is at least {least}, and can be {most}.",
            times=fmt(fill["typed"] / fill["automatic"], 2),
            automatic=seconds(fill["automatic"]),
            percent="%d" % (round(100.0 * too_low(fill)),),
            least=say(fill["pressure"]),
            most=say(most_pressure(fill)),
        )
    )


def seconds(value):
    """A time with two digits, as sure as it is: "0.32 s", "1.3 s", "12 s"."""
    return "%s s" % fmt(value, 2)


def force_text(newtons):
    """A clamp force: "46 kN (4.7 t)", "20 N"."""
    if newtons < 1000.0:
        return "%s N" % fmt(newtons, 2)
    return "%s kN (%s t)" % (fmt(newtons / 1000.0, 2), fmt(newtons / 9806.65, 2))


# What molders count for the machine, MPa on the area seen along the opening: 2 to 5 US tons on a square inch
# (hitechmoldtool.com, engineersedge.com and others). The packing after the fill, which is not estimated, needs it.
MACHINE = (27.6, 69.0)


def machine_force(fill):
    """(least, most) N of the machine that molders would look for, by their rule of thumb; None when the area
    is not known, and of a part that does not fill."""
    if not fill.get("seen") or fill["verdict"] == "short":
        return None
    return tuple(max(p * fill["seen"], fill["clamp"]) for p in MACHINE)


def machine_text(fill):
    least, most = machine_force(fill)
    return tr("{least} to {most}", least=force_text(least), most=force_text(most))


def grams(value):
    return "%s g" % fmt(value, 3)


def millimetres(value):
    return "%s mm" % fmt(value, 3)


def place_text(place, length=None):
    """Where something is: "X 148 mm, Y 2 mm, Z 1 mm"."""
    length = length or millimetres
    return ", ".join("%s %s" % (axis, length(value)) for axis, value in zip("XYZ", place))


def sentences(fill, stress=None, length=None):
    """What the results of a fill mean and what to try, the most important first. fill: the summary's
    "molding" (simulation_molding.Molding). stress(MPa), length(mm): as the design shows them."""
    length = length or millimetres
    say = stress or (lambda v: "%s MPa" % fmt(v, 2))
    state = fill["verdict"]
    share = fill["pressure"] / fill["highest"]
    out = []
    verdict = tfmt("{estimate}: {verdict}.", estimate=ESTIMATE, verdict=VERDICTS[state][1])
    if state == "short":
        out.append(
            tjoin(" ", [
                verdict,
                tr("About {percent} % of the part fills, then the melt has set or the machine cannot push harder.",
                   percent=fmt(100.0 * fill["filled"], 2)),
            ])
        )
    else:
        out.append(
            tjoin(" ", [
                verdict,
                tr("It takes about {time} and {pressure} at the injection location ({percent} % of what the machine "
                   "gives).",
                   time=seconds(fill["seconds"]),
                   pressure=pressure_text(fill, say),
                   percent=fmt(100.0 * share, 2)),
            ])
        )
    if is_slow(fill):
        out.append(slow_text(fill, say))
    grade = grade_text(PLASTICS.get(fill.get("plastic")) or {})
    if grade:
        out.append(grade)
    if fill.get("limited") and state != "short":
        out.append(
            tr("The machine reached its highest pressure after {time} and filled slower from there.", time=seconds(fill["limited"]))
        )
    out.append(
        tr("Cooling takes about {time} more: the thickest wall ({thickness}, near {place}) decides.",
            time=seconds(fill["cooling"]),
            thickness=length(fill["thickest"]),
            place=place_text(fill["thickest_at"], length),
        )
    )
    if state == "short":
        out.append(
            tr("As it does not fill, no clamp force can be told. The whole part would weigh {mass}.", mass=grams(fill["mass"]))
        )
    else:
        out.append(
            tjoin(" ", [
                tr("While it fills, the melt presses the mold open with about {force}.", force=force_text(fill["clamp"])),
                tr("The packing after that presses much harder and is not estimated: by the molders' rule of thumb the "
                   "machine has to hold {force}.", force=machine_text(fill))
                if machine_force(fill)
                else tr("The packing after that presses much harder and is not estimated."),
                tr("The part weighs {mass}.", mass=grams(fill["mass"])),
            ])
        )
    out += next_steps(fill, length)
    return out


def next_steps(fill, length=None):
    """What would make it better, as sentences."""
    out = []
    state = fill["verdict"]
    plastic = PLASTICS.get(fill.get("plastic")) or {}
    if state != "easy":
        cures = []
        if fill["locations"] == 1:
            cures.append(tr("move the injection location nearer to the middle of the part, or add one"))
        else:
            cures.append(tr("move the injection locations so that every way is short"))
        cures.append(tr("make the thin walls thicker"))
        if plastic and fill["melt"] < plastic["melt"][1] - 1.0:
            cures.append(tr("make the melt hotter"))
        if is_slow(fill):
            cures.append(tr("fill faster (Automatic: {time})", time=seconds(fill["automatic"])))
        out.append(tr("To fill it more easily: {cures}.", cures=tjoin("; ", cures)))
    welds, traps = fill.get("welds") or [], fill.get("traps") or []
    if welds:
        count = fill.get("weld_count") or len(welds)
        out.append(
            trn("{count} weld line where fronts meet, the longest {length} long near {place}: weak, and often visible. "
                "Moving the injection location moves it.",
                "{count} weld lines where fronts meet, the longest {length} long near {place}: weak, and often visible. "
                "Moving the injection location moves them.",
                count,
                count=_number_word(count),
                length=(length or millimetres)(welds[0]["length"]),
                place=place_text(welds[0]["place"], length))
        )
    else:
        out.append(tjoin(" ", [tr("No weld lines found."), WELDS_TOLD]))
    if fill.get("last") and state != "short":
        last = place_text(fill["last"]["place"], length)
        out.append(
            tr("It fills last near {place}: at the edge of the mold, where air can get out.", place=last)
            if fill["last"]["edge"]
            else tr("It fills last near {place}: inside the mold, so it needs a gap there for the air.", place=last)
        )
    traps = [t for t in traps if t["place"] != (fill.get("last") or {}).get("place")]
    if traps and state != "short":
        out.append(
            trn("{count} more place where air can be shut in: {places}.",
                "{count} more places where air can be shut in: {places}.",
                len(traps),
                count=_number_word(len(traps)),
                places="; ".join(place_text(t["place"], length) for t in traps[:3]))
        )
    if fill.get("hollow"):
        out.append(
            tr("It has a hollow that is closed all round: no mold can make that in one piece. Open it, or make the "
            "part of two.")
        )
    if fill.get("chunky"):
        out.append(
            tr("Parts of it are too thick for this estimate (it is made for walls at least 4 times as wide as "
            "thick): take the numbers there as rough.")
        )
    return out


def _number_word(number):
    """A sentence's first number: written out in English, in figures in a translation."""
    words = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")  # no-tr
    if number >= len(words):
        return str(number)
    return words[number] if language() == "en" else pair(words[number], str(number))


def short(fill):
    """(state, a few words) for the legend."""
    state, words = VERDICTS[fill["verdict"]]
    words = core.after_colon(words)
    if is_slow(fill):
        words = tr("{verdict}; a slow fill, so pressures are at least what is shown", verdict=words)
    return state, tfmt("{estimate}: {verdict}", estimate=ESTIMATE, verdict=words)


def rows(fill, say=None, stress=None, length=None):
    """[(name, text)] of the numbers of a fill, for the results panel, the report and the AI. say(°C),
    stress(MPa), length(mm): as the design shows them."""
    say = say or (lambda t: "%s °C" % fmt(t))
    stress = stress or (lambda v: "%s MPa" % fmt(v, 2))
    length = length or millimetres
    known = PLASTICS.get(fill.get("plastic")) or {}
    out = [
        (tr("Material"), known.get("name", fill.get("plastic", ""))),
        (tr("Filled"), "%s %%" % fmt(100.0 * fill["filled"], 3)),
        (tr("Injection Pressure"), pressure_text(fill, stress)),
        (
            tr("Injection Time"),
            seconds(fill["seconds"])
            if fill.get("typed")
            else tr("{time} (Automatic)", time=seconds(fill["seconds"])),
        ),
        (tr("Melt Temperature"), say(fill["melt"])),
        (tr("Mold Surface Temperature"), say(fill["mold"])),
        (
            tr("Clamp Force"),
            (
                tr("not known: the part does not fill")
                if fill["verdict"] == "short"
                else tr("{force} while it fills", force=force_text(fill["clamp"]))
            ),
        ),
        *(
            [(tr("Machine's Clamp Force"), tr("{force} (rule of thumb, with packing)", force=machine_text(fill)))]
            if machine_force(fill)
            else []
        ),
        (
            tr("Mold Opens Along"),
            tr("Square to its largest flat side") if fill["opening"] == FLAT else fill["opening"].upper(),
        ),
        (tr("Solidified Plastic"), tr("{percent} % of the wall on average", percent=fmt(100.0 * fill["set"], 2))),
        (tr("Time to Ejection Temperature"), seconds(fill["cooling"])),
        (tr("Thickest Wall"), length(fill["thickest"])),
        (tr("Longest Way"), length(fill["way"])),
        (tr("Weight"), grams(fill["mass"])),
    ]
    return out


# -- one estimate ----------------------------------------------------------------------------------------
WELDS_TOLD = (
    tr("Only weld lines behind an opening or between two injection locations are told; fronts can also "
    "close behind a thick rim.")
)
FAR = 6.0  # times the thickness: how far back the flows are followed that meet at a weld line
PLACES = 12  # most weld lines and air traps that are listed


def melt_of(plastic, now):
    """The flow's Melt of a plastic at the temperatures of a process."""
    from . import simulation_molding_flow as flow

    cold = flow.Cold(
        now["melt"],
        now["mold"],
        plastic.get("sets", plastic["eject"]),
        spread(plastic),
        thicker(plastic, now["melt"]),
    )
    return flow.Melt(viscosity(plastic, now["melt"]), cold, softens(plastic, now["melt"]))


def estimate(points, tets, places, key, opts, solid=None, cancelled=None, told=None):
    """The whole estimate for a mesh. places: where melt comes in ([x, y, z] mm); key: of PLASTICS; opts:
    the molding settings; solid: density of the plastic when cold (kg/m3), for the weight.

    Returns (summary, {result key: array per point, nan where it has none}, [(s, pressures (MPa) then)]). told(share, words) hears how
    far it is."""
    import numpy as np

    from . import simulation_molding_flow as flow

    say = told or (lambda share, words: None)
    plastic = PLASTICS[key]
    now = process(opts, plastic)
    say(0.0, tr("Measuring the walls"))
    cavity = flow.Cavity(points, tets, cancelled)
    gates = [cavity.gate(place) for place in places]
    if not gates:
        raise flow.FlowError(NO_LOCATION)
    melt = melt_of(plastic, now)
    far, _near = cavity.reach(sorted({p for g in gates for p in g}))
    if not np.isfinite(far[cavity.own > 0]).all():
        raise flow.FlowError(
            tr("The part is in pieces that do not touch, and melt gets only into those with an injection location. "
            "Join them, or make a study for each.")
        )
    say(0.02, tr("Looking for the best injection time"))
    automatic = flow.easiest_seconds(cavity, melt, far, plastic["rate"])[0]
    asked = now["seconds"] or automatic
    fill = flow.Fill(
        cavity,
        melt,
        gates,
        asked,
        now["highest"],
        cancelled,
        lambda share: say(0.05 + 0.9 * share, tr("Filling: {percent} %", percent="%d" % round(100.0 * share))),
    ).run()
    say(0.96, tr("Looking for weld lines and shut-in air"))
    here = cavity.own > 0
    got = np.isfinite(fill.times)
    times = np.where(got, fill.times, np.nan)
    clock, _shares, pushed, _flow = np.array(fill.history).T
    when = np.interp(np.where(got, fill.times, clock[-1]), clock, np.maximum.accumulate(pushed))
    # (a slow fill needs up to so much more than what comes out: is_slow)
    more = 1.0 / (1.0 - too_low({"typed": now["seconds"], "automatic": automatic}))
    sure = confidence(more * when / now["highest"], fill.frozen)
    sure = np.where(got, sure, np.nan)
    thick = float(np.average(cavity.thickness[here], weights=cavity.own[here]))
    edge = float(
        np.median(
            np.linalg.norm(
                cavity.points[cavity.edges[:, 0]] - cavity.points[cavity.edges[:, 1]], axis=1
            )
        )
    )
    met = flow.welds(
        cavity, np.where(got, fill.times, np.inf), max(FAR * thick, 2.5 * edge), gates, WELD
    )
    until = cavity.to_points(
        flow.cooling(
            cavity.half, cavity.d, cools(plastic), now["melt"], now["mold"], plastic["eject"]
        )
    )
    volume = float(cavity.own.sum())
    longest = _top_share(until, cavity.own, 0.99)
    hottest = int(np.argmin(np.where(here, np.abs(until - longest), np.inf)))
    opening = now["opening"]
    axes = {"x": (1.0, 0, 0), "y": (0, 1.0, 0), "z": (0, 0, 1.0)}
    if opening == "auto":
        seen = {k: flow.seen_area(cavity, axes[k]) for k in "zyx"}
        opening = max("zyx", key=lambda k: round(seen[k], 6))
        # (a component that is turned: X, Y and Z are not its own ways, and see it smaller than it is)
        flat = flow.largest_side(cavity)
        if flow.seen_area(cavity, flat) > 1.02 * seen[opening]:
            opening, axes[FLAT] = FLAT, flat
    traps, spots, last = _air(cavity, fill, flow, flow.at_edge(cavity, axes[opening]))
    lines, meetings = [], flow.groups(cavity, met > 0)
    for rows in meetings[:PLACES]:
        spot = cavity.points[rows]
        lines.append(
            {
                "length": float(np.linalg.norm(np.ptp(spot, axis=0))),
                "angle": float(np.median(met[rows])),
                "place": _spot(
                    spot[int(np.argmin(np.linalg.norm(spot - spot.mean(axis=0), axis=1)))]
                ),
                "seconds": float(np.median(fill.times[rows])),
            }
        )
    lines.sort(key=lambda r: -r["length"])
    set_share = float(np.average(fill.frozen[here], weights=cavity.own[here]))
    share = fill.top / now["highest"]
    done = {
        "plastic": key,
        "verdict": verdict(fill.filled, more * share, set_share),
        "filled": fill.filled,
        "pressure": fill.top,
        "highest": now["highest"],
        "seconds": fill.seconds_taken,
        "typed": now["seconds"] or None,
        "automatic": automatic,
        "limited": fill.limited,
        "melt": now["melt"],
        "mold": now["mold"],
        "clamp": flow.most_force(cavity, fill, axes[opening]),
        "opening": opening,
        "seen": flow.seen_area(cavity, axes[opening]),
        "set": set_share,
        "cooling": longest,
        "thickest": float(cavity.thickness[hottest]),
        "thickest_at": _spot(cavity.points[hottest]),
        "way": float(far[here].max()),
        "volume": volume,
        "mass": volume * float(solid or plastic["dense"]) * 1e-6,
        "locations": len(gates),
        "welds": lines,
        "weld_count": len(meetings),
        "traps": traps,
        "last": last,
        "chunky": bool(
            float(cavity.volumes[cavity.d > 2.3].sum()) > 0.2 * volume
            or far[here].max() < 4.0 * thick
        ),
        "hollow": flow.closed_hollow(cavity),
        "history": [[float(v) for v in row] for row in fill.history],
        "steps": fill.steps,
    }
    columns = {
        "fill_time": times,
        "fill_confidence": 100.0 * sure,
        "fill_pressure": np.where(got, fill.pressure, np.nan),
        "solidified": 100.0 * fill.frozen,
        "eject_time": until,
        "weld_lines": np.where(got, met, np.nan),
        "air_traps": np.where(got, spots, np.nan),
        "wall_thickness": cavity.thickness,
    }
    for name in columns:
        columns[name] = np.where(here, columns[name], np.nan)
    return done, columns, fill.fields


def _spot(point):
    return [float(round(v, 4)) for v in point]


def _top_share(values, weights, share):
    """The value that `share` of the weight stays under."""
    import numpy as np

    order = np.argsort(values)
    sums = np.cumsum(weights[order])
    return float(values[order][min(int(np.searchsorted(sums, share * sums[-1])), len(order) - 1)])


def _air(cavity, fill, flow, edge):
    """(the air traps, 1 per point that is in one, the last place to fill). edge: per point whether it
    is where the halves of the mold meet: air gets out there, so it is no trap."""
    import numpy as np

    marks = np.zeros(len(cavity.points))
    got = np.isfinite(fill.times)
    if not got.any():
        return [], marks, None
    end = float(fill.times[got].max())
    traps, last = [], None
    for k, (point, wait) in enumerate(flow.last_places(cavity, fill.times)):
        row = {"place": _spot(cavity.points[point]), "seconds": float(fill.times[point])}
        # (the front is ragged on the mesh: a corner of the part can be full a moment before a place beside it)
        with_it = got & (fill.times >= fill.times[point] - flow.LATER * end)
        around = next(rows for rows in flow.groups(cavity, with_it) if point in rows)
        row["edge"] = bool(edge[around].any())
        if k == 0:
            last = row
        if row["edge"] or fill.filled < FILLED:  # (a front that has set is full of last places)
            continue
        least = fill.times[point] - max(min(0.5 * wait, flow.LATER * end), 1e-12)
        late = got & (fill.times >= least)
        for rows in flow.groups(cavity, late):
            if point in rows:
                marks[rows] = 1.0
        if len(traps) < PLACES:
            traps.append(row)
    return traps, marks, last
