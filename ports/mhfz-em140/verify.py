"""Check the local two-form WASM build and both Hunters' Pub routes."""

import argparse
from configparser import ConfigParser
import json
from pathlib import Path
from struct import unpack_from
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from map_port import EXT, GMD, QDL, quest_data, read_arc
import registry


def verify(out):
    ids = ("mhfz-em140", "mhfz-em140-zenith")
    data = registry.load()
    table, claims, _ = registry.validate(data)
    mod = out / "runtime_mods" / ids[0]
    rom = mod / "romfs/nativeNX"
    expected = {k for (kind, k), owner in claims.items() if kind == "path" and owner in ids}
    files = [f.relative_to(rom).as_posix().casefold() for f in rom.rglob("*") if f.is_file()]
    assert sorted(files) == sorted(expected), ("RomFS", set(files) ^ expected)
    registry.check_mods(out / "runtime_mods", data)
    ini = ConfigParser(interpolation=None)
    ini.read(mod / "mod.ini", encoding="utf8")
    assert ini["mod"]["id"] == ids[0] and ini["mod"]["kind"] == "wasm"
    assert ini["mod"]["wasm"] == "shiginryu.wasm"
    wasm = (mod / "shiginryu.wasm").read_bytes()
    raw = (mod / "content.json").read_bytes()
    assert wasm.startswith(b"\0asm\1\0\0\0") and raw in wasm
    content = json.loads(raw)
    for mid, area, monster, quest in zip(ids, (8, 1), content["monsters"], content["quests"], strict=True):
        port = data[mid]
        (rec,) = port["quests"]
        sid, qid = port["species"], rec["id"]
        route = f"{ids[0]}\t{qid}\t{sid}\tmh.legacy\t{rec['stars']}\t{rec['map']}"
        assert route in table.splitlines(), route
        assert quest["quest_id"] == qid and quest["star"] == 10 + rec["stars"]
        assert "required_map" not in quest
        assert monster["id"] == sid
        icon_path = monster["texture"]["path"].replace("\\", "/")
        icon = (rom / (icon_path + ".tex")).read_bytes()
        assert unpack_from("<3I", icon, 8) == (0x04002001, 0x10701, 65536) and len(icon) == 65560
        rows = read_arc(rom / f"loc/arc/quest/q{qid}.arc")
        ext, _, _, _, actual_area = quest_data(rows, qid)
        assert actual_area == area and (ext[19], ext[46], ext[48]) == (5, 4, 4)
        loose = {EXT: ".ext", QDL: ".qdl", GMD: ".gmd"}
        matched = set()
        for (name, kind), value in rows.items():
            if kind in loose:
                rel = name.replace("\\", "/") + loose[kind]
                assert rel.lower() in expected and (rom / rel).read_bytes() == value, rel
                matched.add(rel.lower())
        assert len(matched) == 9, (mid, matched)
    ai = json.loads((out / "ai.json").read_bytes())
    bands = [row for pair in ai["pairs"] for i in pair for row in ai["tables"][str(i)]["bands"]]
    assert len(bands) == 70 and all(sum(w for _, w in row) == 32 for row in bands)
    assert bytes(m for row in bands for m, w in row for _ in range(w)) in wasm
    print(f"Checked both em140 forms, {len(files)} RomFS paths, quest data and 2240 selector tickets.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="Build root, not the runtime_mods subdirectory")
    if not __debug__:
        parser.error("Run without -O or PYTHONOPTIMIZE")
    verify(parser.parse_args().out)
