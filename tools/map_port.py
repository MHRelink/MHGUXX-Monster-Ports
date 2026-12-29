"""Move a GU 1.4.0 single-target Hub mod to a retail map in a new local build.

Requires Python 3.10+ and the user's own game data. Example:
  python map_port.py --source runtime_mods/pink-rathian --quest 12000257 \
      --species 257 --template nativeNX/loc/arc/quest/q0011210.arc --map 23 \
      --out new-build/runtime_mods

Change the matching port.json quest's map to 23. The resulting module replaces
the old one for that quest. Never enable both. Do not commit the generated files.
Only the first large monster's placement is copied from the donor. No custom
stages, multi-target routes, ecology, invasions or area-transition AI are added.
"""
import argparse
from configparser import ConfigParser
import json
import math
from pathlib import Path
import re
import shutil
import struct
from tempfile import TemporaryDirectory
import zlib

EXT, QDL, GMD, BOSS = 0x1BBFD18E, 0x00E0BB1C, 0x242BB29A, 0x2553701D
BOSS_DIR = "quest\\boss\\setEmMain\\"
LANGS = ('eng', 'fre', 'ger', 'ita', 'spa', 'chS', 'chT')
ENTRY = struct.Struct('<64s4I')


def read_arc(path):
    """Read a small GU quest ARC. Member names never become filesystem paths."""
    if path.stat().st_size > 16 * 1024**2:
        raise ValueError(f"Expected a quest archive: {path}")
    raw = path.read_bytes()
    magic, version, count, _ = struct.unpack_from('<4sHHI', raw)
    start = 12 + count * ENTRY.size
    if (magic, version) != (b'ARC\0', 17) or not 1 <= count <= 256 or start > len(raw):
        raise ValueError(f"Invalid GU quest ARC v17: {path}")
    rows = {}
    for pos in range(12, start, ENTRY.size):
        label, kind, size, flags, offset = ENTRY.unpack_from(raw, pos)
        name = label.split(b'\0', 1)[0].decode('ascii')
        expected = flags & 0x3fffffff
        if (offset < start or not size or offset + size > len(raw)
                or not 1 <= expected <= 1024**2 or not name or len(name) > 63
                or (name, kind) in rows):
            raise ValueError(f"Bad quest record {name}")
        part = raw[offset:offset + size]
        stream = zlib.decompressobj()
        try:
            body = stream.decompress(part, expected+1)
        except zlib.error:
            if len(part) != expected:
                raise ValueError(f"Corrupt quest record {name}") from None
            body = part
        else:
            if not stream.eof or stream.unused_data:
                raise ValueError(f"Invalid compressed size for {name}")
        if len(body) != expected:
            raise ValueError(f"Invalid size for {name}")
        rows[name, kind] = body
    return rows


def encode_arc(rows):
    table_size = 12 + ENTRY.size * len(rows)
    result = bytearray((table_size + 32767) // 32768 * 32768)
    struct.pack_into('<4sHHI', result, 0, b'ARC\0', 17, len(rows), 0)
    for i, ((name, kind), body) in enumerate(rows.items()):
        part = zlib.compress(body, 4)
        ENTRY.pack_into(result, 12+i*ENTRY.size, name.encode('ascii'), kind,
                        len(part), len(body) | 0x40000000, len(result))
        result.extend(part)
    return result


def quest_data(rows, quest):
    # A quest's pointer array has fifteen entries. The first five refer to
    # large-monster positions. Night uses +100 in EXT but the base ID in QDL.
    ext_name = f'loc\\quest\\questData\\questData_{quest:07d}'
    qdl_name = f'loc\\quest\\questLink\\questLink_{quest:07d}'
    ext = rows.get((ext_name, EXT), b'')
    qdl = rows.get((qdl_name, QDL), b'')
    if (len(ext) != 369 or len(qdl) != 308 or ext[:8] != struct.pack('<fI', 203., 1)
            or qdl[:8] != ext[:8] or struct.unpack_from('<I', ext, 12)[0] != quest
            or any(struct.unpack_from('<I', qdl, p)[0] != BOSS for p in range(8, 108, 20))):
        raise ValueError(f"Quest {quest} has unsupported EXT or QDL")
    point = qdl[12:28].split(b'\0')[0].decode('ascii')
    if not re.fullmatch(rf'b_m{ext[20] % 100:02d}em[0-9]{{3}}_[0-9]{{2}}', point):
        raise ValueError("Primary spawn does not match the quest map")
    key = BOSS_DIR + point, BOSS
    body = rows.get(key, b'')
    if len(body) != 32:
        raise ValueError("Expected a single fixed spawn")
    version, count, index, area, angle, x, y, z = struct.unpack('<fIII4f', body)
    if ((version, count, index) != (1., 1, 0) or not 1 <= area <= 13
            or not all(map(math.isfinite, (angle, x, y, z)))):
        raise ValueError("Unsupported primary spawn")
    return ext, qdl, point, body, area


def field_text(body, qid):
    """Replace map-specific client and brief. Keep title, goal and failure text."""
    label = f'questData_{qid}'.encode()
    start = 41 + len(label)
    if (body[:4] != b'GMD\0' or body[40:start] != label + b'\0'
            or struct.unpack_from('<4I', body, 24) != (7, 0, len(body)-start, len(label))):
        raise ValueError("Unsupported seven-field quest text")
    fields = body[start:].decode('utf8').split('\0')
    if len(fields) != 8 or fields[-1] or not fields[4]:
        raise ValueError("Expected a quest goal")
    fields[1], fields[2] = "Relink", fields[4]
    text = '\0'.join(fields).encode('utf8')
    return body[:32] + struct.pack('<I', len(text)) + body[36:start] + text


def relocate(rom, quest, species, template, map_id):
    """Prepare all writes in memory. The caller owns a fresh build directory."""
    if not (1 <= map_id <= 127 and 1 <= map_id % 100 <= 27):
        raise ValueError("Select a retail EXT map (1..27 or 101..127)")
    donor = re.fullmatch(r'q([0-9]{7})\.arc', template.name)
    if not donor:
        raise ValueError("Select the original GU qNNNNNNN.arc")
    original = read_arc(template)
    target, _, _, point, area = quest_data(original, int(donor[1]))
    if target[20] != map_id:
        raise ValueError(f"Template is for map {target[20]}, expected {map_id}")

    path = Path(f'loc/arc/quest/q{quest}.arc')
    rows = read_arc(rom / path)
    ext, qdl, old, _, _ = quest_data(rows, quest)
    tag = f'em{species & 255:03d}_{species >> 8:02d}'
    if (ext[16] != 0 or not old.endswith(tag)
            or any(struct.unpack_from('<H', ext, p)[0] != species for p in (32, 100))
            or any(struct.unpack_from('<H', ext, p)[0] for p in (113, 126, 139, 152))
            or any(qdl[p:p+16].rstrip(b'\0') != b'b_m00em000_00' for p in range(32, 112, 20))
            or any(qdl[p:p+16].rstrip(b'\0') != b'z_m00d_000' for p in range(112, 172, 20))):
        raise ValueError("Expected one matching custom hunt without secondary actor routes")
    new = f'b_m{map_id % 100:02d}{tag}'
    updates = {}
    out = {}
    texts = {f'{lang}\\quest\\questData\\questData_{quest}_{lang}' for lang in LANGS}
    for (name, kind), body in rows.items():
        if kind == BOSS and name == BOSS_DIR + old:
            name, body = BOSS_DIR + new, point
        elif kind in (EXT, QDL, GMD):
            if kind == GMD and name not in texts:
                raise ValueError(f"Unexpected text resource {name}")
            # Avoid constructing output paths from any unverified member.
            if kind == EXT and name != f'loc\\quest\\questData\\questData_{quest}':
                raise ValueError("Unexpected second EXT")
            if kind == QDL and name != f'loc\\quest\\questLink\\questLink_{quest}':
                raise ValueError("Unexpected second QDL")
            loose = Path(name.replace('\\', '/') + {EXT:'.ext', QDL:'.qdl', GMD:'.gmd'}[kind])
            if (rom / loose).read_bytes() != body:
                raise ValueError(f"Different ARC and loose data: {loose}")
            if kind == EXT:
                body = ext[:20] + target[20:22] + ext[22:]
            elif kind == QDL:
                body = qdl[:12] + new.encode('ascii').ljust(16, b'\0') + qdl[28:]
            else:
                body = field_text(body, quest)
            updates[loose] = body
        if (name, kind) in out:
            raise ValueError(f"Conflicting spawn name: {name}")
        out[name, kind] = body
    if len(updates) != 2 + len(LANGS):
        raise ValueError("Missing loose quest resources")
    updates[path] = encode_arc(out)
    return updates, area


def build(source, template, quest, species, map_id, out):
    source, template, out = (Path(p).resolve() for p in (source, template, out))
    if not 10_000_000 <= quest <= 99_999_999 or not 1 <= species <= 4095:
        raise ValueError("Invalid quest or species")
    dest = out / source.name
    if dest.exists() or dest.is_symlink() or out.is_relative_to(source):
        raise FileExistsError(dest)
    config = ConfigParser(interpolation=None)
    config.read(source/'mod.ini', encoding='utf-8-sig')
    if config['mod']['id'] != source.name or config['mod']['game'] != '1.4.0':
        raise ValueError("Expected a named GU 1.4.0 Runtime Mod folder")
    data = json.loads((source/'content.json').read_bytes())
    hunts = [q for q in data['quests'] if q['quest_id'] == quest]
    if (len(hunts) != 1 or hunts[0].get('required_species') != species
            or hunts[0].get('category') != 'hub'
            or any(k in hunts[0] for k in ('required_map', 'player_start_area', 'intro', 'pub_menu'))
            or sum(m['id'] == species for m in data['monsters']) != 1):
        raise ValueError("Expected a standard Hub quest owned by this module")
    rom = Path('romfs/nativeNX')
    updates, area = relocate(source / rom, quest, species, template, map_id)

    def check_paths(folder, names):
        for name in names:
            path = Path(folder) / name
            if name in ('.git', 'enabled.txt', 'load_order.txt') or path.is_symlink() or path.resolve() != path:
                raise ValueError(f"Unexpected module path {path}")
        return []

    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as tmp:
        stage = Path(tmp) / source.name
        shutil.copytree(source, stage, ignore=check_paths)
        for rel, body in updates.items():
            (stage / rom / rel).write_bytes(body)
        if dest.exists():
            raise FileExistsError(dest)
        stage.rename(dest)
    print(f'{source.name} quest={quest} species={species} map_id={map_id} area={area}')
    print(f'Local build: {dest}')
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--template', required=True, type=Path)
    parser.add_argument('--quest', required=True, type=int)
    parser.add_argument('--species', required=True, type=int)
    parser.add_argument('--map', required=True, type=int, dest='map_id')
    parser.add_argument('--out', required=True, type=Path)
    build(**vars(parser.parse_args()))
