"""Final checks shared by the full v1.2 build and the local controller rebuild."""
import json
import sys

import materials
from ice_inputs import MOD_ID, PORTRAIT, QUEST, SPECIES

INI = f'''[mod]
id = {MOD_ID}
name = Anjanath - Iceborne
version = 1.2.0
api = 1
game = 1.4.0
kind = native
native = anjanath.dll
native_windows_x86_64 = anjanath.dll
native_android_aarch64 = libanjanath.so
'''


def verify_pair(folder, *, prepared=False):
    """The V1 action interface and the V2 fallback must publish the same hunt."""
    expected = dict(quest_id=QUEST, category='hub', star=3, group=[0, 0, 0],
                    unlock={'kind': 'always'}, required_species=SPECIES, icons=[QUEST])
    items = None
    portraits = [PORTRAIT]
    if prepared:
        portraits.append(dict(PORTRAIT, path=PORTRAIT['path'].replace('GUI\\', 'gui\\')))
    for file, hits in (('content.json', 199), ('actions.json', 26)):
        raw = (folder / file).read_bytes()
        if not 0 < len(raw) <= 65536:
            raise ValueError(f'{file}: unexpected manifest size')
        batch = json.loads(raw)
        monster, = batch['monsters']
        if (batch['quests'] != [expected] or monster['id'] != SPECIES or
                monster['icon_texture'] not in portraits):
            raise ValueError(f'{file}: unexpected Hub registration')
        base = materials.LEGACY_BASE if prepared else materials.BASE
        if (sorted(row['id'] for row in batch['items']) != list(range(base, base + 8))
                or (items is not None and batch['items'] != items)):
            raise ValueError(f'{file}: unexpected item declarations')
        items = batch['items']
        ctl = monster['controller']
        if not prepared and (items != materials.items() or ctl.get('rewards') != materials.bonuses()):
            raise ValueError(f'{file}: stale materials or rewards')
        if (len(ctl['moves']) != 174 or ctl['attack_rows'] != 49 or ctl.get('trace')
                or sum(len(m.get('hits', [])) for m in ctl['moves']) != hits):
            raise ValueError(f'{file}: expected the em100 v0.9 combat layout')
    return True


if __name__ == '__main__':
    from sources import check
    dest = check(sys.argv[1]) / 'delivery/runtime_mods' / MOD_ID
    verify_pair(dest)
    (dest / 'mod.ini').write_text(INI, encoding='utf8', newline='\n')
    print('Anjanath v1.2 Hub and fallback match', QUEST, SPECIES)
