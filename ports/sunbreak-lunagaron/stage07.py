"""Regenerate the v0.7 Hub hunt from local Sunbreak and GU inputs."""
import argparse
import struct

from build import MOD, SPECIES, QUEST, ASSETS, convert
from source import check
import portrait
from pub_quests import TOWER, encode, tower_recipe


INI = f"""[mod]
id = {MOD}
name = Lunagaron
version = 0.7.0
api = 1
game = 1.4.0
kind = native
native = luna.dll
native_windows_x86_64 = luna.dll
native_android_aarch64 = libluna.so
"""


def check_hub(rom, batch):
    monster, = batch['monsters']
    quest, = batch['quests']
    expected = dict(quest_id=QUEST, category='hub', star=3, group=[0, 0, 0],
                    unlock={'kind': 'always'}, required_species=SPECIES, icons=[QUEST])
    if quest != expected or monster['id'] != SPECIES or monster['icon_texture'] != portrait.PORTRAIT:
        raise ValueError('Unexpected stock Hub quest, icon or owner')
    ctl = monster['controller']
    moves = ctl['moves']
    if (len(moves) != 627 or ctl.get('trace') or ctl['attack_rows'] != 52
            or sum(len(m.get('hits', ())) for m in moves) != 505
            or any((m['id'], m['clip']) != (i, (i // 254) * 256 + i % 254 + 1)
                   for i, m in enumerate(moves))):
        raise ValueError('Unexpected v0.7 motion, clip or attack layout')
    ext = (rom / f'loc/quest/questData/questData_{QUEST}.ext').read_bytes()
    qdl = (rom / f'loc/quest/questLink/questLink_{QUEST}.qdl').read_bytes()
    links = [qdl[i:i+16].split(b'\0', 1)[0] for i in range(12, len(qdl)-15, 20)]
    if (len(ext) != 369 or struct.unpack_from('<I', ext, 12)[0] != QUEST or ext[20] != 17
            or any(struct.unpack_from('<H', ext, i)[0] != SPECIES for i in (32, 100))
            or struct.unpack_from('<9I', ext, 49) != (0, 0, 23400, 0, 2340, 0, 0, 1180, 0)
            or len(qdl) != 308 or links[0] != b'b_m17em181_00'
            or links[8:14] != [b'rem_791181', b'rem_891181', b'rem_991181',
                               b'rem_000000', b'rem_791181', f'supp_{QUEST}'.encode()]):
        raise ValueError('Unexpected Tower map, boss, fees or reward links')
    for rel in (ASSETS.relative, portrait.RESOURCE, f'loc/arc/quest/q{QUEST}.arc'):
        if not (rom / rel).stat().st_size:
            raise ValueError(f'Empty resource: {rel}')


def from_source(run):
    run = check(run)
    dest = run / 'candidate/runtime_mods' / MOD
    scratch = run / 'hub-inputs'
    for path in (dest, scratch, run/'ir', run/'encoded'):
        if path.resolve() != path or path.exists():
            raise FileExistsError(f'Use a fresh marked run for the source build: {path}')
    writer = run / 'writer-build/release/relink-monster-writer.exe'
    if writer.resolve() != writer or not writer.is_file():
        raise ValueError('Expected the shared writer in this workspace')
    for rel in ('bank4.json', 'rsz/action_param_data.json', 'brain/act_018.json', 'params/motions.json'):
        if not (run / rel).is_file():
            raise FileNotFoundError(f'Missing {rel}. Run catalog, data, think_data and params/motions first.')
    scratch.mkdir()
    batch = convert(run, scratch)
    rom = scratch / 'romfs/nativeNX'
    # The common driver applies any registered retail donor after this stage.
    task, = batch['quests']
    batch['quests'] = [tower_recipe(rom, task, MOD)]
    check_hub(rom, batch)
    payload = encode(batch)
    (scratch / 'content.json').write_bytes(payload)
    (scratch / 'mod.ini').write_text(INI, encoding='utf8')
    dest.parent.mkdir(parents=True, exist_ok=True)
    scratch.rename(dest)
    print('Rebuilt', MOD, '0.7.0, Hub', QUEST, 'species', SPECIES, 'map', TOWER,
          'manifest bytes', len(payload))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run")
    from_source(parser.parse_args().run)
