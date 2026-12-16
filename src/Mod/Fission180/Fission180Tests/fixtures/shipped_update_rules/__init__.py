# SPDX-License-Identifier: LGPL-2.1-or-later
"""The update check's rules as installs in the field run them: byte-for-byte copies of
fission180/version_core.py and fission180/update_core.py from 0.1.0-beta.4.4.1 (0f927c4700). The
same two files shipped unchanged in every release from 0.1.0-beta.4.3.2 to 0.1.0-beta.4.4.1 and in
every release of the Experimental: VR line (0.1.0-beta.4.3.2.vr.3, .vr.3.1, .vr.4: 6579a747f7).

Fission180Tests/unit/test_vr_line_ended.py runs them on the releases GitHub lists once
0.1.0-beta.4.5.0 (VR joined the main line, as a beta) is out: what a VR-line install and a
4.4.x install see without anyone changing their code. Never edit these copies: they are what
was shipped. (Only the tests import them; Fission 180 itself never does.)
"""
