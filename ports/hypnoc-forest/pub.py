"""Read the checked-out registry. The shared menu builder owns hunts.tsv."""
import sys
from birds import BIRDS, MAP, OWNER, REPOSITORY

sys.path.insert(0, str(REPOSITORY / 'tools'))
import registry


def catalog():
    data = registry.load()
    table, claims, _ = registry.validate(data)
    for bird in BIRDS:
        record = data[bird.module]
        if (record['state'] != 'active' or record['era'] != 'spinoff'
                or record.get('runtime_module', bird.module) != OWNER
                or record['species'] != bird.species or record['icon']['code'] != bird.icon
                or record['icon']['path'] != bird.key.lower()
                or record['maps'] != ([] if bird.variant else [MAP])
                or record['hooks']):
            raise ValueError(f'{bird.module}: registry and WASM port disagree')
        quest, = record['quests']
        if (quest['id'], quest['map'], quest['stars'], quest['rem']) != (
                bird.quest, MAP, bird.stars, bird.quest % 100_000):
            raise ValueError(f'{bird.module}: wrong hunt registration')
    if claims['custom-map', MAP] != OWNER:
        raise ValueError(f'Expected {OWNER} to own the Great Forest')
    return data, table


def check(paths):
    data, table = catalog()
    actual = (paths.out / 'hunts.tsv').read_text(encoding='utf-8-sig')
    if actual != table:
        raise ValueError('Stale Pub catalog. Rebuild from this checkout.')
    registry.check_mods(paths.out / 'runtime_mods', data)
