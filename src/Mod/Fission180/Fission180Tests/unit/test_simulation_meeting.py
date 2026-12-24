# SPDX-License-Identifier: LGPL-2.1-or-later
"""simulation_meeting: the faces of two bodies that can come to touch."""

import unittest

from fission180 import simulation_io as sio
from fission180 import simulation_meeting as meeting


class Surfaces(unittest.TestCase):
    def test_smooth_faces_stop_at_an_edge(self):
        mesh = sio.PlainMesh()
        mesh.nodes = {1: (0, 0, 0), 2: (1, 0, 0), 3: (0, 1, 0), 4: (0, 0, -1), 5: (1, 1, 0.1), 6: (1, 1, -1)}
        mesh.volumes = {1: (1, 2, 3, 4), 2: (2, 5, 3, 6)}
        skin = [(1, 1), (2, 1), (1, 2), (2, 2)]
        on, beyond = meeting.smooth_faces(mesh, [(1, 1)], skin)
        self.assertEqual(on, [(1, 1), (2, 1)])
        self.assertEqual(beyond, [(1, 2), (2, 2)])  # (both go down from its rim)
        # a wall that stands up from the edge 1-2: neither on it nor round its rim
        mesh.nodes.update({7: (0.5, 0, 1), 8: (0.5, -1, 0)})
        mesh.volumes[3] = (1, 2, 7, 8)
        self.assertEqual(meeting.smooth_faces(mesh, [(1, 1)], [(1, 1), (2, 1), (3, 1)]), ([(1, 1), (2, 1)], []))


if __name__ == "__main__":
    unittest.main()
