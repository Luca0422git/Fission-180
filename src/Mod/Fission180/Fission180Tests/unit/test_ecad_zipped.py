# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parts as websites hand them out (ecad/zipped.py). Every zip here is made by the test, of a part made by the test; the folders in
them are laid out as the usual websites do it."""

import stat
import zipfile

import pytest

from fission180.ecad import files, zipped
from fission180.ecad import lib_ops as lib
from fission180.ecad import model as m
from fission180.ecad.kicad import mod, sym

STEP = "ISO-10303-21;\nEND-ISO-10303-21;\n"
EAGLE = """<?xml version="1.0"?><!DOCTYPE eagle SYSTEM "eagle.dtd"><eagle version="9.6.2"><drawing><layers>
<layer number="1" name="Top" color="4" fill="1"/><layer number="94" name="Symbols" color="4" fill="1"/></layers><library>
<packages><package name="TWO"><smd name="A" x="-1" y="0" dx="1" dy="1" layer="1"/><smd name="B" x="1" y="0" dx="1" dy="1" layer="1"/></package></packages>
<symbols><symbol name="S"><wire x1="0" y1="0" x2="5" y2="0" width="0.2" layer="94"/><pin name="P" x="0" y="0"/><pin name="N" x="5" y="0" rot="R180"/></symbol></symbols>
<devicesets><deviceset name="THING" prefix="D"><gates><gate name="G$1" symbol="S" x="0" y="0"/></gates><devices><device name="" package="TWO">
<connects><connect gate="G$1" pin="P" pad="A"/><connect gate="G$1" pin="N" pad="B"/></connects><technologies><technology name=""/></technologies></device></devices></deviceset></devicesets>
</library></drawing></eagle>"""


def texts(name="REG9", footprint=None, model="", also=()):
    """(.kicad_sym, .kicad_mod) of a small regulator. `footprint`: what the symbol's field says ("" nothing)."""
    design = m.new_design()
    lib.new_part(design, name, "U", "A regulator")
    lib.set_pins(design, name, lib.read_pins("1\tVIN\tpower_in\tleft\n2\tGND\tpower_in\n3\tVOUT\tpower_out"))
    lib.use_family(design, name, "sot23", {})
    library = lib.to_write(design, [name], "x")
    print_ = library.footprints[0]
    print_.name = name + "_SOT"
    print_.models = [m.Model3D(path=model, offset=[0.5, 0, 0.1])] if model else []
    m.set_field(library.symbols[0], "Footprint", print_.name if footprint is None else footprint)
    return sym.write(library), mod.save(print_)[0]


def packed(path, **inside):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as box:
        for name, text in inside.pop("files").items():
            box.writestr(name, text)
    return path


def opened(tmp_path, files_):
    out = tmp_path / "out"
    out.mkdir()
    return zipped.read(packed(tmp_path / "part.zip", files=files_), out)


def whole(found, model=True):
    """One part: a symbol whose footprint is in the library, with its 3D model."""
    library = found.library
    assert len(library.symbols) == 1 and len(library.footprints) == 1
    design = m.new_design()
    did = lib.take_in(design, library)
    part = next(one for one in did.added if isinstance(one, m.Part))
    assert part.footprint == design.library.footprints[0].id and not lib.why_not(design, part.name)
    assert bool(library.footprints[0].models) == model
    if model:
        assert library.footprints[0].models[0].path.lower().endswith((".step", ".stp"))
    return library.footprints[0]


# -------------------------------------------------------------------------------------------------- the usual layouts
def test_flat(tmp_path):
    symbol, footprint = texts()
    found = opened(tmp_path, {"REG9.kicad_sym": symbol, "REG9_SOT.kicad_mod": footprint, "REG9.step": STEP, "how-to-import.htm": "<html>"})
    assert found.loose == {whole(found).id}  # (nobody said where the model stands)


def test_a_folder_for_each_program(tmp_path):
    """With KiCad's in a dated folder, one for each version, and other programs' files beside."""
    symbol, footprint = texts(footprint="footprints:REG9_SOT")
    old, _old = texts("REG9")
    found = opened(tmp_path, {
        "KiCADv6/2024-01-01_10-20/2024-01-01.kicad_sym": symbol, "KiCADv6/2024-01-01_10-20/footprints.pretty/REG9_SOT.kicad_mod": footprint,
        "KiCad/old/2023.kicad_sym": old, "3D/REG9.STEP": STEP, "Altium/REG9.txt": "x", "EAGLE/REG9.scr": "x",
    })  # fmt: skip
    whole(found)


def test_one_folder_with_all_programs(tmp_path):
    """The footprint's own words say where the model stands, under another folder's name."""
    symbol, footprint = texts(footprint="SamplesLib:REG9_SOT", model="REG9.stp")
    found = opened(tmp_path, {
        "LIB_REG9/KiCad/REG9.kicad_sym": symbol, "LIB_REG9/KiCad/REG9_SOT.kicad_mod": footprint, "LIB_REG9/KiCad/REG9.lib": "EESchema-LIBRARY",
        "LIB_REG9/3D/REG9.stp": STEP, "LIB_REG9/EAGLE/REG9.lbr": EAGLE,
    })  # fmt: skip
    footprint = whole(found)
    assert not found.loose and footprint.models[0].offset == [0.5, 0, 0.1]
    assert found.library.symbols[0].name == "REG9"  # (KiCad's, not EAGLE's)


def test_only_eagle(tmp_path):
    found = opened(tmp_path, {"EAGLE/THING.lbr": EAGLE, "THING.step": STEP})
    whole(found)
    joined = lib.connections(found.library.parts[0], found.library.symbols[0], found.library.footprints[0])
    names = {pin.number: pin.name for pin in found.library.symbols[0].pins}
    assert {names[pin]: pads for pin, pads in joined.items()} == {"P": ["A"], "N": ["B"]}


def test_half_of_it_for_kicad(tmp_path):
    """A KiCad symbol without a footprint, and all of it for EAGLE: EAGLE's."""
    found = opened(tmp_path, {"REG9.kicad_sym": texts()[0], "THING.lbr": EAGLE})
    whole(found, model=False)
    assert any("no STEP file" in note for note in found.notes)


def test_several_footprints(tmp_path):
    symbol, footprint = texts(footprint="")
    other = footprint.replace("REG9_SOT", "REG9_BIG")
    found = opened(tmp_path, {"a.kicad_sym": symbol, "REG9_SOT.kicad_mod": footprint, "REG9_BIG.kicad_mod": other, "REG9_BIG.step": STEP, "x.step": STEP})
    assert m.field_value(found.library.symbols[0], "Footprint") and any("2 footprints fit" in note for note in found.notes)
    assert [bool(one.models) for one in sorted(found.library.footprints, key=lambda f: f.name)] == [True, False]
    assert any("not stated" in note for note in found.notes)


def test_only_a_footprint(tmp_path):
    found = opened(tmp_path, {"REG9_SOT.kicad_mod": texts()[1], "REG9.step": STEP})
    assert not found.library.symbols and found.library.footprints[0].models


# ----------------------------------------------------------------------------------------------------- what is refused
@pytest.mark.parametrize("files_, words", [
    ({"a.step": STEP}, "only a 3D model"), ({"readme.txt": "x"}, "no KiCad or EAGLE part"), ({"a.lib": "EESchema", "a.dcm": "x"}, "KiCad 5"),
    ({"a.kicad_sym": "(kicad_symbol_lib"}, "cannot be read"),
])  # fmt: skip
def test_refused(tmp_path, files_, words):
    with pytest.raises(zipped.ZipError, match=words):
        opened(tmp_path, files_)


def test_no_zip(tmp_path):
    (tmp_path / "x.zip").write_text("not a zip")
    for name, words in (("x.zip", "no zip file"), ("y.zip", "not there")):
        with pytest.raises(zipped.ZipError, match=words):
            zipped.look(tmp_path / name)


def test_nothing_gets_out_of_the_folder(tmp_path):
    symbol, footprint = texts()
    link = zipfile.ZipInfo("link.kicad_mod")
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    path, out = tmp_path / "deep" / "part.zip", tmp_path / "deep" / "out"
    out.mkdir(parents=True)
    with zipfile.ZipFile(path, "w") as box:
        for name in ("../bad.kicad_mod", "a/../../bad.kicad_mod", "/bad.kicad_mod", "C:\\bad.kicad_mod", "..\\bad.kicad_mod"):
            box.writestr(name, footprint)
        box.writestr(link, "/etc/passwd")
        box.writestr("run.py", "raise SystemExit")
        box.writestr("__MACOSX/._REG9.kicad_sym", "x")
        box.writestr('od"d:/REG9.kicad_sym', symbol)
    found = zipped.read(path, out)
    assert [one.name for one in found.library.symbols] == ["REG9"] and not found.library.footprints
    assert sum("leads out" in note for note in found.notes) == 5 and any("only a link" in note for note in found.notes)
    everything = {one.relative_to(tmp_path).as_posix() for one in tmp_path.rglob("*") if one.is_file()}
    assert everything == {"deep/part.zip", "deep/out/od_d_/REG9.kicad_sym"}


def test_too_big(tmp_path, monkeypatch):
    monkeypatch.setattr(zipped, "MOST_ONE", 1000)
    with pytest.raises(zipped.ZipError, match="too big"):
        opened(tmp_path, {"a.kicad_mod": "x" * 5000})
    monkeypatch.setattr(zipped, "MOST_FILES", 1)
    with pytest.raises(zipped.ZipError, match="2 files"):
        zipped.look(packed(tmp_path / "many.zip", files={"a": "", "b": ""}))


def test_a_damaged_one(tmp_path):
    path = packed(tmp_path / "part.zip", files={"REG9.kicad_mod": texts()[1]})
    data = bytearray(path.read_bytes())
    data[60:90] = b"\xff" * 30
    path.write_bytes(data)
    (tmp_path / "out").mkdir()
    with pytest.raises(zipped.ZipError, match="damaged"):
        zipped.read(path, tmp_path / "out")


# ---------------------------------------------------------------------------------------------- among the other files
def test_which_zips_are_ours(tmp_path):
    symbol, footprint = texts()
    ours = packed(tmp_path / "a.zip", files={"a.kicad_sym": symbol, "a.kicad_mod": footprint})
    step, other = packed(tmp_path / "b.zip", files={"b.step": STEP}), packed(tmp_path / "c.zip", files={"c.txt": "x"})
    assert [files.is_ours(one) for one in (ours, step, other, tmp_path / "none.zip")] == [True, False, False, False]
    assert files.is_library(ours) and files.kind_of(ours) == "zip"
    library, report = files.read_library(ours)
    assert library.symbols and library.footprints
