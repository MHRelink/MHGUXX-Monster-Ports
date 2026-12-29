"""Recompile against locally prepared v1.1 assets. Do not copy previous binaries."""
from pathlib import Path
import json
import shutil
import sys

import challenge
from hub import verify_pair
from ice_inputs import GENERATED, PREPARED
from pub_quests import encode
from sources import MOD_ID, check, write


def copy_local(source, dest, relative):
    path = source / relative
    if (not path.is_file() or path.resolve() != path or path.stat().st_size == 0):
        raise ValueError(f'Missing or redirected input: {path}')
    target = dest / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    with path.open('rb') as src, target.open('xb') as dst:
        shutil.copyfileobj(src, dst)


def build(run, prepared, generated):
    verify_pair(prepared)
    mod = run / 'delivery/runtime_mods' / MOD_ID
    for name in GENERATED:
        copy_local(generated, run / 'gen', name)
    for name in PREPARED:
        copy_local(prepared, mod, name)
    quest = challenge.build(mod / 'romfs/nativeNX')
    quest['icons'] = [quest['quest_id']]
    for name in ('content.json', 'actions.json'):
        batch = json.loads((prepared / name).read_bytes())
        batch['quests'] = [quest]
        write(mod / name, encode(batch))


if __name__ == '__main__':
    build(check(sys.argv[1]), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
