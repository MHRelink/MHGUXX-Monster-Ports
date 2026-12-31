"""Recompile against locally prepared v1.1 assets. Do not copy previous binaries."""
from pathlib import Path
import json
import shutil
import sys

import challenge
from migrate_materials import rebuild_carves, upgrade
from hub import verify_pair
from ice_inputs import GENERATED, PORTRAIT, PREPARED, prepared_input
from pub_quests import encode
from sources import MOD_ID, check, write


def copy_local(path, dest, relative):
    if (not path.is_file() or path.resolve() != path or path.stat().st_size == 0):
        raise ValueError(f'Missing or redirected input: {path}')
    target = dest / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with path.open('rb') as src, target.open('xb') as dst:
        shutil.copyfileobj(src, dst)


def build(run, prepared, generated):
    verify_pair(prepared, prepared=True)
    mod = run / 'delivery/runtime_mods' / MOD_ID
    for name in GENERATED:
        copy_local(generated / name, run / 'gen', name)
    for name in PREPARED:
        src = prepared_input(prepared, name)
        if name.endswith('/em180_00.arc'):
            if not src.is_file() or src.resolve() != src:
                raise ValueError(f'Missing or redirected input: {src}')
            (mod / name).parent.mkdir(parents=True, exist_ok=True)
            write(mod / name, rebuild_carves(src))
        else:
            copy_local(src, mod, name)
    quest = challenge.build(mod / 'romfs/nativeNX')
    quest['icons'] = [quest['quest_id']]
    for name in ('content.json', 'actions.json'):
        batch = json.loads((prepared / name).read_bytes())
        upgrade(batch)
        batch['monsters'][0]['icon_texture'] = PORTRAIT
        batch['quests'] = [quest]
        write(mod / name, encode(batch))


if __name__ == '__main__':
    build(check(sys.argv[1]), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
