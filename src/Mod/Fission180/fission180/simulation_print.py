# SPDX-License-Identifier: LGPL-2.1-or-later
"""3D-printed bodies of a study, the document side: their settings kept with the study (its data's
"printed": {body name: settings}) and what a solve does with them. The rules and the numbers with
their sources are in simulation_print_core.py."""

from . import bodies, mass_exact
from . import simulation_core as core
from . import simulation_print_core as print_core

KEY = "printed"


def _sim():
    from . import simulation

    return simulation


def options(study, body, data=None):
    """The print settings of a body in a study, None for a body that is not printed."""
    data = data if data is not None else _sim().study_data(study)
    return print_core.options((data.get(KEY) or {}).get(body.Name))


def printed_bodies(study):
    """[(body, settings)] of the printed bodies that are in the study."""
    data = _sim().study_data(study)
    if not data.get(KEY):
        return []
    rows = [(body, options(study, body, data)) for body in _sim().study_bodies(study)]
    return [row for row in rows if row[1]]


def set_options(study, body, opts):
    """Make a body 3D-printed in this study (a partial dict changes its settings), None: not."""
    sim = _sim()
    data = sim.study_data(study)
    kept = dict(data.get(KEY) or {})
    if opts is None:
        kept.pop(body.Name, None)
    else:
        kept[body.Name] = print_core.options({**(kept.get(body.Name) or {}), **opts})
    if kept:
        data[KEY] = kept
    else:
        data.pop(KEY, None)
    sim._save(study, sim.STUDY_PROP, data)


_SHARES = {}  # (what a body's rough share depends on) -> it


def rough_share(body, opts):
    """About how much of a body is solid, from its faces (the solve works it out in the mesh)."""
    from . import shape_id

    try:
        key = shape_id.of(body.Shape), repr(sorted(opts.items())), str(body.Placement)
    except Exception:
        key = None
    if key is None or key not in _SHARES:
        shape = bodies.global_shape(body, copy=False)
        up, upright, level = core.unit_vector(opts["direction"]), 0.0, 0.0
        for face in shape.Faces:
            try:
                u0, u1, v0, v1 = face.ParameterRange
                n = face.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
                lies = min(abs(n.x * up[0] + n.y * up[1] + n.z * up[2]), 1.0)
                if face.Surface.TypeId != "Part::GeomPlane":
                    lies = 0.5
            except Exception:
                lies = 0.5
            level += face.Area * lies
            upright += face.Area * (1.0 - lies**2) ** 0.5
        found = print_core.rough_share(mass_exact.volume(shape), upright, level, opts)
        if key is None:
            return found
        if len(_SHARES) > 200:
            _SHARES.clear()
        _SHARES[key] = found
    return _SHARES[key]


def effective(study, body, name, props, data=None):
    """simulation.study_material's (name, props) of a body, changed when it is printed."""
    opts = options(study, body, data)
    if opts is None:
        return name, props
    return print_core.effective(name, props, opts, rough_share(body, opts))


def wall_sizes(study, volumes):
    """{body name: element size (mm)} for the printed bodies of a study; volumes: [(body, mm3)]."""
    rows = [(body.Name, options(study, body), volume) for body, volume in volumes]
    return print_core.wall_sizes([row for row in rows if row[1]])


def checks(study):
    """[(level, sentence)] of the pre-check: what is estimated, said before the solve."""
    sim, out = _sim(), []
    for body in sim.study_bodies(study):
        _name, props, _source = sim.study_material(study, body)
        printed = props.get("printed")
        if not printed:
            continue
        if (printed["solid"].get("youngs_mpa") or 0.0) > print_core.PLASTICS_BELOW:
            plain = sim.material_label(print_core.plain_name(_name))
            out.append(("warning", print_core.NOT_A_PLASTIC % (body.Label, plain)))
    return out


# -- a solve ---------------------------------------------------------------------------------------
class Prints:
    """The printed bodies of one solve: which mix every element is, and what is written for them.
    Made on the caller's thread, shares() runs in the background when the mesh is read."""

    def __init__(self, study, owners):
        self.bodies = {}  # solid number of the model -> (body name, label, material name, props)
        for index, body in enumerate(owners, 1):
            name, props, _source = _sim().study_material(study, body)
            if props.get("printed"):
                self.bodies[index] = (body.Name, body.Label, name, props)
        self.alone = len(owners) == 1
        self.mixes = {}  # solid number -> [(share, [element ids])]
        self.even = []  # labels of bodies whose elements could not be told apart
        self.coarse = []  # notes on elements larger than the walls
        self.cards = {}  # name of a mix -> {"elastic", "orientation": its name}
        self.axes = []  # the *ORIENTATION cards
        self.node_shares = {}  # solid number -> {node: share}

    def __bool__(self):
        return bool(self.bodies)

    def shares(self, plain):
        """(background) sorts the elements of the printed bodies into mixes."""
        import numpy as np

        if not self.bodies:
            return
        ids = sorted(plain.nodes)
        row = {n: k for k, n in enumerate(ids)}
        xyz = np.array([plain.nodes[n] for n in ids], dtype=float)
        for index, (_name, label, _material, props) in self.bodies.items():
            group = plain.groups.get("Solid", {}).get(index)
            if group is not None:
                elements = [e for e in group[0] if e in plain.volumes]
            elif self.alone:
                elements = list(plain.volumes)
            else:
                self.even.append(label)
                continue
            table = np.array([[row[n] for n in plain.volumes[e][:4]] for e in elements])
            some = xyz[table]  # the elements' usual edge
            edges = np.linalg.norm(some[:, [0, 1, 2]] - some[:, [1, 2, 3]], axis=2)
            note = print_core.wall_note(label, props["printed"], float(np.median(edges)))
            if note:
                self.coarse.append(note)
            found = print_core.solid_shares(xyz, table, props["printed"]).tolist()
            self.mixes[index] = print_core.bins(dict(zip(elements, found)))
            total, count = {}, {}
            for share, some in self.mixes[index]:
                for e in some:
                    for n in plain.volumes[e]:
                        total[n] = total.get(n, 0.0) + share
                        count[n] = count.get(n, 0) + 1
            self.node_shares[index] = {n: total[n] / count[n] for n in total}

    def rows(self, index, elements):
        """The solver's material rows of printed solid `index`: [(name of the mix, Young's modulus along
        the layers, Poisson's ratio, density, [element ids])]; their cards are in self.cards."""
        _body, _label, name, props = self.bodies[index]
        printed = props["printed"]
        axes, card = print_core.orientation(index, printed["direction"])
        if card not in self.axes:
            self.axes.append(card)
        r = printed["infill"] / 100.0
        out = []
        for k, (share, some) in enumerate(self.mixes.get(index) or [(printed["share"], elements)]):
            mix = "%s#%d.%d" % (name, index, k)
            text, along = print_core.elastic_cards(props, share)
            self.cards[mix] = {"elastic": text, "orientation": axes, "share": share}
            density = (printed["solid"]["density"] or 1000.0) * print_core.mixed(share, r)
            out.append((mix, along, float(props["poisson"]), density, some))
        return out

    def conductivity(self, index, share):
        printed = self.bodies[index][3]["printed"]
        value = printed["solid"]["conductivity"]
        inside = print_core.conducts(value, printed["infill"] / 100.0)
        return print_core.mixed(share, inside / value) * value

    def densities(self, sizes):
        """{body name: mean density (kg/m3)} of the printed bodies as the mesh has them; sizes: {element:
        volume}."""
        out = {}
        for index, (body, _label, _name, props) in self.bodies.items():
            printed, mixes = props["printed"], self.mixes.get(index)
            if not mixes:
                continue
            solid, whole = 0.0, 0.0
            for share, some in mixes:
                volume = sum(sizes[e] for e in some)
                solid, whole = solid + share * volume, whole + volume
            share = solid / whole if whole else 1.0
            density = printed["solid"]["density"] or 1000.0
            out[body] = density * print_core.mixed(share, printed["infill"] / 100.0)
        return out

    def notes(self):
        found = [
            print_core.ESTIMATE % (label, print_core.describe(props["printed"]))
            for _name, label, _material, props in self.bodies.values()
        ]
        return found + self.coarse + [print_core.WITHOUT_GROUPS % label for label in self.even]

    def safety(self, index, stress, node_ids, basis):
        """The safety factor at nodes of printed solid `index`; stress: their (n, 6) stresses as
        simulation_io.result_arrays has them. None when it has no strength."""
        import numpy as np

        printed = self.bodies[index][3]["printed"]
        strength = core.strength(printed["solid"], basis)
        if strength is None:
            return None
        known = self.node_shares.get(index) or {}
        shares = np.array([known.get(n, printed["share"]) for n in node_ids], dtype=float)
        return print_core.safety(stress, shares, strength, printed)
