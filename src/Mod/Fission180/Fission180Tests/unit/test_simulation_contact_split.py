# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_io.split_contacts with three bodies: each contact is between its own two bodies."""

import unittest

from fission180 import simulation_io as sio
from Fission180Tests.unit.test_simulation_io import _two_tets


class ThreeBodies(unittest.TestCase):
    """A and B share a face; C stands beside them: an edge of it is A's, a whole face of it B's."""

    def setUp(self):
        mesh = self.mesh = _two_tets()
        both = set(mesh.volumes[10]) & set(mesh.volumes[11])
        self.x, self.y, self.z = sorted(both)
        self.far = next(n for n in mesh.volumes[11] if n not in both)
        mesh.nodes[90] = (5.0, -5.0, 1.0)
        mesh.volumes[12] = (self.x, self.y, self.far, 90)
        mesh.groups["Solid"][3] = ([12], sorted(mesh.volumes[12]))

    def test_a_body_glued_to_both_stays_glued(self):
        pair = {"label": "A and B", "type": "separation", "a": [1, 3], "b": [2]}
        pair.update(own=[(1, 2)], stay=[(3, 2)])
        found = sio.split_contacts(self.mesh, [pair], {})[0]
        # (the edge all three share stays one)
        self.assertEqual([self.z], [n for n, _twin in found["pairs"]])
        volumes = self.mesh.volumes
        self.assertEqual({self.x, self.y, self.far}, set(volumes[12]) & set(volumes[11]))
        self.assertEqual([[10], [11]], [[v for v, _f in found[k]] for k in ("a_faces", "b_faces")])

    def test_the_edge_an_earlier_contact_cut_is_the_next_ones_too(self):
        pairs = [
            {"label": "A and B", "type": "separation", "a": [1], "b": [2]},
            {"label": "C and B", "type": "sliding", "a": [3], "b": [2]},
        ]
        found = sio.split_contacts(self.mesh, pairs, {})
        volumes, pairs = self.mesh.volumes, dict(found[1]["pairs"])
        self.assertEqual({self.x, self.y, self.far}, set(pairs))
        self.assertEqual(set(pairs.values()), {n for n in volumes[11] if n not in found[0]["pairs"][-1]})
        self.assertFalse(set(volumes[12]) & set(volumes[11]))


if __name__ == "__main__":
    unittest.main()
