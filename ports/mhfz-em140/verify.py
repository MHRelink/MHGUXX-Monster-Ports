"""Check the local two-form WASM build against both reservations, not Pub activation."""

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
    _, claims, _ = registry.validate(data)
    mod = out / "runtime_mods" / ids[0]
    rom = mod / "romfs/nativeNX"
    expected = {k for (kind, k), owner in claims.items() if kind == "path" and owner in ids}
    files = [f.relative_to(rom).as_posix().casefold() for f in rom.rglob("*") if f.is_file()]
    assert sorted(files) == sorted(expected), ("RomFS", set(files) ^ expected)
    ini = ConfigParser(interpolation=None)
    ini.read(mod / "mod.ini", encoding="utf8")
    assert ini["mod"]["id"] == ids[0] and ini["mod"]["kind"] == "wasm"
    assert ini["mod"]["wasm"] == "shiginryu.wasm"
    wasm = (mod / "shiginryu.wasm").read_bytes()
    raw = (out / "content.json").read_bytes()
    assert wasm.startswith(b"\0asm\1\0\0\0") and raw in wasm
    content = json.loads(raw)
    assert sorted(i["id"] for i in content["items"]) == sorted(i for mid in ids for i in data[mid]["items"])
    for mid, area, monster, quest in zip(ids, (8, 1), content["monsters"], content["quests"], strict=True):
        port = data[mid]
        (rec,) = port["quests"]
        sid, qid = port["species"], rec["id"]
        assert monster["id"] == quest["required_species"] == sid and quest["quest_id"] == qid
        assert quest["category"] == "hub" and quest["star"] == 10 + rec["stars"]
        assert monster["texture"]["code"] == port["icon"]["code"] in quest["icons"]
        assert monster["texture"]["path"].replace("\\", "/").lower() == port["icon"]["path"].lower()
        rows = read_arc(rom / f"loc/arc/quest/q{qid}.arc")
        ext, qdl, spawn, _, actual_area = quest_data(rows, qid)
        assert ext[20] == rec["map"] and actual_area == area
        assert spawn == f"b_m{rec['map']:02}em{sid % 256:03}_{sid // 256:02}"
        assert all(unpack_from("<H", ext, off)[0] == sid for off in (32, 100))
        for slot in (7, 8, 9):
            start = 12 + 20 * (slot + 1)
            assert qdl[start : start + 16].split(b"\0")[0] == f"rem_{slot}{rec['rem']:05d}".encode()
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
